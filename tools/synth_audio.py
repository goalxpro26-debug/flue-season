#!/usr/bin/env python3
"""
Flue Season -- fully synthesized audio (numpy only, deterministic).

Warm / tactile / clay-wood-fire palette for a casual bread-oven wall
building game at dusk.  No downloads, no sampled or AI audio: every
waveform below is generated from oscillators, filtered noise and
seeded random crackle.

Outputs (relative to the project root, derived from this file):
    sounds/wav/<name>.wav   22050 Hz, 16-bit mono
    sounds/<name>.sound     Defold sound component per sound
    sounds/sounds.go        audio_manager + one component per sound

Music loops are composed on an exact bar grid and every note / pad /
crackle is added with wrap-around, so tails that run past the end
continue at the start and the loop seam is continuous (verified
numerically at the end of the run).

Run:  python3 tools/synth_audio.py
"""

import math
import wave
from pathlib import Path

import numpy as np

SR = 22050  # Hz; warm palette, half the file size of 44100
PROJECT = Path(__file__).resolve().parent.parent
WAV_DIR = PROJECT / "sounds" / "wav"
SOUND_DIR = PROJECT / "sounds"

# ---------------------------------------------------------------- helpers


def t_axis(dur):
    return np.arange(int(round(dur * SR)), dtype=np.float64) / SR


def midi_freq(m):
    return 440.0 * 2.0 ** ((m - 69) / 12.0)


def raised_cosine_env(n, attack, release):
    """Smooth 0->1->0 envelope; attack/release in seconds."""
    env = np.ones(n)
    a = min(n, int(attack * SR))
    r = min(n, int(release * SR))
    if a > 0:
        env[:a] *= 0.5 - 0.5 * np.cos(np.pi * np.arange(a) / a)
    if r > 0:
        env[-r:] *= 0.5 + 0.5 * np.cos(np.pi * np.arange(r) / r)
    return env


def fade_edges(x, fade_in=0.003, fade_out=0.005):
    """Short fades so one-shots never click."""
    x = x.copy()
    a = min(len(x), int(fade_in * SR))
    r = min(len(x), int(fade_out * SR))
    if a > 0:
        x[:a] *= np.linspace(0.0, 1.0, a)
    if r > 0:
        x[-r:] *= np.linspace(1.0, 0.0, r)
    return x


def normalize(x, peak):
    m = np.max(np.abs(x))
    if m > 0:
        x = x * (peak / m)
    return x


def add_at(buf, sig, start_sec, wrap=False):
    """Add sig into buf at start_sec; optionally wrap past the end."""
    start = int(round(start_sec * SR))
    if wrap:
        idx = (start + np.arange(len(sig))) % len(buf)
        np.add.at(buf, idx, sig)
    else:
        end = min(len(buf), start + len(sig))
        if end > start:
            buf[start:end] += sig[: end - start]
    return buf


def biquad(x, kind, freq, q=0.9, freq_end=None):
    """RBJ biquad, optionally sweeping freq -> freq_end (log) over x.

    Sequential, so only used on short one-shots / bursts.
    """
    y = np.empty_like(x)
    x1 = x2 = y1 = y2 = 0.0
    n = len(x)
    for i in range(n):
        if freq_end is not None and n > 1:
            f = freq * (freq_end / freq) ** (i / (n - 1))
        else:
            f = freq
        w = 2.0 * math.pi * min(f, SR * 0.45) / SR
        alpha = math.sin(w) / (2.0 * q)
        cw = math.cos(w)
        if kind == "lowpass":
            b0, b1, b2 = (1 - cw) / 2, 1 - cw, (1 - cw) / 2
        elif kind == "highpass":
            b0, b1, b2 = (1 + cw) / 2, -(1 + cw), (1 + cw) / 2
        elif kind == "bandpass":  # constant 0 dB peak gain
            b0, b1, b2 = alpha, 0.0, -alpha
        else:
            raise ValueError(kind)
        a0, a1, a2 = 1 + alpha, -2 * cw, 1 - alpha
        xi = x[i]
        yi = (b0 * xi + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2) / a0
        x2, x1 = x1, xi
        y2, y1 = y1, yi
        y[i] = yi
    return y


def noise(dur, seed):
    rng = np.random.default_rng(seed)
    return rng.standard_normal(int(round(dur * SR)))


def pitched(freq, dur, partials, pitch_end_ratio=1.0, pitch_tau=0.05):
    """Sum of sine partials with optional pitch drop.

    partials: list of (harmonic_ratio, amplitude, decay_rate_per_sec).
    Pitch glides from freq toward freq*pitch_end_ratio exponentially.
    """
    t = t_axis(dur)
    glide = pitch_end_ratio + (1.0 - pitch_end_ratio) * np.exp(-t / pitch_tau)
    phase = 2.0 * np.pi * freq * np.cumsum(glide) / SR
    out = np.zeros_like(t)
    for ratio, amp, decay in partials:
        out += amp * np.sin(ratio * phase) * np.exp(-decay * t)
    return out


def pluck(freq, dur=1.4, bright=1.0, decay=3.2):
    """Additive plucked string / marimba-ish tone (harmonics die fast)."""
    partials = [
        (1.0, 1.00, decay),
        (2.0, 0.45 * bright, decay * 1.9),
        (3.0, 0.22 * bright, decay * 2.8),
        (4.0, 0.10 * bright, decay * 3.8),
        (5.01, 0.05 * bright, decay * 5.0),
    ]
    x = pitched(freq, dur, partials)
    # tiny pick transient
    click = biquad(noise(0.02, seed=int(freq) % 10007), "bandpass", freq * 3, q=1.2)
    x[: len(click)] += 0.18 * click * np.exp(-t_axis(0.02) * 160)
    return fade_edges(x, 0.002, 0.03)


def pad_note(freq, dur):
    """Warm detuned pad voice with slow swell."""
    t = t_axis(dur)
    env = raised_cosine_env(len(t), attack=min(0.7, dur * 0.3),
                            release=min(1.1, dur * 0.45))
    x = (np.sin(2 * np.pi * freq * t)
         + 0.55 * np.sin(2 * np.pi * freq * 1.003 * t + 0.7)
         + 0.28 * np.sin(2 * np.pi * freq * 2.0 * t)
         + 0.10 * np.sin(2 * np.pi * freq * 3.0 * t))
    return x * env


def crackle_into(buf, count, seed, gain, wrap=False, t_start=0.0, t_end=None):
    """Sparse fire-crackle pops: tiny decaying noise bursts."""
    rng = np.random.default_rng(seed)
    span = (t_end if t_end is not None else len(buf) / SR) - t_start
    for _ in range(count):
        at = t_start + rng.random() * span
        dur = 0.008 + rng.random() * 0.025
        n = int(dur * SR)
        burst = rng.standard_normal(n)
        burst = np.diff(np.concatenate([[0.0], burst]))  # crude highpass
        burst *= np.exp(-np.arange(n) / SR * (90 + rng.random() * 120))
        burst *= gain * (0.35 + rng.random() * 0.65)
        add_at(buf, burst, at, wrap=wrap)
    return buf


# ------------------------------------------------------------------- sfx


def sfx_click():
    dur = 0.07
    x = pitched(1650, dur, [(1, 1.0, 90), (2.7, 0.35, 140)],
                pitch_end_ratio=0.72, pitch_tau=0.015)
    tap = biquad(noise(dur, 101), "bandpass", 2600, q=1.0)
    x += 0.5 * tap * np.exp(-t_axis(dur) * 110)
    return fade_edges(normalize(x, 0.55))


def sfx_select():
    """Soft clay tap / picking a brick up: hollow pot-like partials."""
    dur = 0.20
    x = pitched(330, dur, [(1, 1.0, 26), (1.62, 0.55, 34), (2.71, 0.30, 48),
                           (4.15, 0.14, 70)],
                pitch_end_ratio=0.94, pitch_tau=0.04)
    thump = biquad(noise(dur, 202), "lowpass", 700)
    x += 0.55 * thump * np.exp(-t_axis(dur) * 55)
    return fade_edges(normalize(x, 0.62))


def sfx_place():
    """Main placement: brick thock + mortar squelch + a little grit."""
    dur = 0.38
    t = t_axis(dur)
    # low thock, pitch dropping as the brick seats
    x = pitched(150, dur, [(1, 1.15, 17), (2.02, 0.55, 26),
                           (3.1, 0.28, 40), (4.6, 0.12, 62)],
                pitch_end_ratio=0.52, pitch_tau=0.045)
    # clay body knock on top
    x += 0.55 * pitched(285, dur, [(1, 1.0, 30), (1.58, 0.5, 42),
                                   (2.66, 0.22, 60)],
                        pitch_end_ratio=0.9, pitch_tau=0.03)
    # mortar squelch: band-passed noise sweeping down, swelling then dying
    squelch = biquad(noise(dur, 303), "bandpass", 950, q=0.8, freq_end=280)
    squelch_env = (1 - np.exp(-t * 55)) * np.exp(-t * 13)
    x += 1.15 * squelch * squelch_env
    # gritty grains in the mortar
    grit = biquad(noise(dur, 304), "bandpass", 2400, q=0.7, freq_end=1200)
    x += 0.28 * grit * np.exp(-t * 22)
    return fade_edges(normalize(x, 0.86))


def sfx_refuse():
    """Dull, friendly knock -- 'not there', never harsh."""
    dur = 0.24
    x = pitched(185, dur, [(1, 1.0, 24), (1.94, 0.4, 38), (2.9, 0.15, 55)],
                pitch_end_ratio=0.68, pitch_tau=0.05)
    knock = biquad(noise(dur, 404), "lowpass", 520)
    x += 0.7 * knock * np.exp(-t_axis(dur) * 42)
    x = biquad(x, "lowpass", 1500)  # keep it round
    return fade_edges(normalize(x, 0.68))


def sfx_undo():
    """Soft reverse scrape as the brick lifts back, ending in a light pop."""
    dur = 0.32
    t = t_axis(dur)
    scrape = biquad(noise(dur, 505), "bandpass", 420, q=1.1, freq_end=1500)
    # reverse feel: swell up, then stop fairly quickly
    env = (t / dur) ** 1.6 * np.exp(-np.maximum(0, t - 0.24) * 45)
    x = 0.9 * scrape * env
    pop = pitched(520, 0.12, [(1, 1.0, 34), (1.7, 0.4, 50)],
                  pitch_end_ratio=1.35, pitch_tau=0.03)  # pitch lifts
    add_at(x, 0.5 * pop, 0.20)
    return fade_edges(normalize(x, 0.60))


def sfx_rotate():
    """Short whoosh/scrape of a brick turning in the hands."""
    dur = 0.30
    t = t_axis(dur)
    # band centre arcs up then back down: two sweep halves
    half = dur / 2
    n1 = int(half * SR)
    raw = noise(dur, 606)
    whoosh = np.concatenate([
        biquad(raw[:n1], "bandpass", 480, q=1.3, freq_end=1500),
        biquad(raw[n1:], "bandpass", 1500, q=1.3, freq_end=620),
    ])
    env = np.sin(np.pi * t / dur) ** 1.4
    x = whoosh * env
    grit = biquad(noise(dur, 607), "bandpass", 2100, q=0.8)
    x += 0.22 * grit * env
    return fade_edges(normalize(x, 0.55))


def sfx_tick():
    """Gentle wooden clock tick for the last seconds of dusk."""
    dur = 0.07
    x = pitched(940, dur, [(1, 1.0, 85), (2.45, 0.3, 130)],
                pitch_end_ratio=0.88, pitch_tau=0.012)
    tap = biquad(noise(dur, 707), "bandpass", 1800, q=1.1)
    x += 0.4 * tap * np.exp(-t_axis(dur) * 120)
    return fade_edges(normalize(x, 0.50))


def sfx_win():
    """Warm major arpeggio over a pad, fire crackle swelling underneath."""
    dur = 1.30
    x = np.zeros(int(dur * SR))
    for m in (48, 55, 60, 64):  # C major pad bed
        add_at(x, 0.10 * pad_note(midi_freq(m), dur), 0.0)
    for i, m in enumerate((60, 64, 67, 72, 76)):  # C E G C E
        add_at(x, 0.34 * pluck(midi_freq(m), dur=1.0, decay=3.0), i * 0.09)
    crackle_into(x, count=60, seed=808, gain=0.06, t_start=0.05)
    return fade_edges(normalize(x, 0.86), fade_out=0.06)


def sfx_lose():
    """Gentle descending tones as dusk falls; soft, not punishing."""
    dur = 1.10
    x = np.zeros(int(dur * SR))
    for m in (45, 52, 57):  # A minor bed
        add_at(x, 0.09 * pad_note(midi_freq(m), dur), 0.0)
    for i, m in enumerate((69, 65, 62, 57)):  # A F D A, settling down
        add_at(x, 0.30 * pluck(midi_freq(m), dur=0.85, bright=0.7,
                               decay=3.6), i * 0.17)
    return fade_edges(normalize(x, 0.62), fade_out=0.08)


# ------------------------------------------------------------------ music


def bgm_menu():
    """20.0 s seamless loop: 6 bars at 72 bpm, plucked melody over pad.

    Fmaj7 - Am7 - Dm7 - Bbmaj7 - Fmaj7 - Cadd9, resolving back to F.
    Everything is wrap-added so tails cross the seam.
    """
    beat = 60.0 / 72.0
    bar = 4 * beat
    total = 6 * bar
    x = np.zeros(int(round(total * SR)))

    # (bass midi, pad voicing midis)
    chords = [
        (41, [53, 57, 60, 64]),   # Fmaj7
        (45, [57, 60, 64, 67]),   # Am7
        (38, [50, 53, 57, 60]),   # Dm7
        (46, [58, 62, 65, 69]),   # Bbmaj7
        (41, [53, 57, 60, 64]),   # Fmaj7
        (48, [55, 60, 64, 62]),   # Cadd9
    ]
    for i, (bass, voicing) in enumerate(chords):
        at = i * bar
        add_at(x, 0.16 * pitched(midi_freq(bass), bar + 0.8,
                                 [(1, 1.0, 1.1), (2, 0.35, 1.8)]),
               at, wrap=True)
        for m in voicing:
            add_at(x, 0.055 * pad_note(midi_freq(m), bar + 1.0), at, wrap=True)

    # sparse dusk melody: (bar, beat-in-bar, midi)
    melody = [
        (0, 0.0, 69), (0, 1.5, 72), (0, 3.0, 69),
        (1, 0.5, 67), (1, 2.0, 64), (1, 3.5, 69),
        (2, 0.0, 74), (2, 1.5, 72), (2, 2.5, 69),
        (3, 0.0, 70), (3, 2.0, 74), (3, 3.0, 72),
        (4, 0.0, 69), (4, 1.5, 65), (4, 3.0, 69),
        (5, 0.0, 67), (5, 1.5, 64), (5, 2.5, 67),
    ]
    for b, bt, m in melody:
        add_at(x, 0.30 * pluck(midi_freq(m), dur=1.6, decay=2.7),
               b * bar + bt * beat, wrap=True)

    # the oven fire, very far away
    crackle_into(x, count=26, seed=909, gain=0.012, wrap=True)
    return normalize(x, 0.75)


def bgm_game():
    """20.0 s seamless loop: 8 bars at 96 bpm, soft marimba pattern.

    C - G - Am - F | C - G - F - G, resolving back to C.  Eighth-note
    marimba arpeggio, gentle bass, trowel-soft offbeat shaker, quiet pad,
    sparse pluck melody in the second half.  All wrap-added.
    """
    beat = 60.0 / 96.0
    bar = 4 * beat
    total = 8 * bar
    x = np.zeros(int(round(total * SR)))

    # (bass midi, triad midis for pad/marimba)
    chords = [
        (36, [60, 64, 67]),   # C
        (43, [59, 62, 67]),   # G
        (45, [57, 60, 64]),   # Am
        (41, [57, 60, 65]),   # F
        (36, [60, 64, 67]),   # C
        (43, [59, 62, 67]),   # G
        (41, [57, 60, 65]),   # F
        (43, [59, 62, 67]),   # G
    ]
    pattern = [0, 1, 2, 1, 0, 1, 2, 1]  # eighth-note arpeggio shape
    for i, (bass, triad) in enumerate(chords):
        at = i * bar
        for bt, amp in ((0.0, 0.20), (2.0, 0.15), (3.5, 0.08)):
            add_at(x, amp * pitched(midi_freq(bass), 1.0,
                                    [(1, 1.0, 3.4), (2, 0.3, 5.0)]),
                   at + bt * beat, wrap=True)
        for m in triad:
            add_at(x, 0.040 * pad_note(midi_freq(m), bar + 0.8), at, wrap=True)
        for step, idx in enumerate(pattern):
            accent = 1.0 if step % 2 == 0 else 0.72
            note = triad[idx] + 12
            add_at(x, 0.16 * accent * pluck(midi_freq(note), dur=0.55,
                                            bright=0.8, decay=6.5),
                   at + step * 0.5 * beat, wrap=True)
        # soft offbeat shaker, like a trowel skimming mortar
        for bt in (0.5, 1.5, 2.5, 3.5):
            burst = biquad(noise(0.06, seed=1000 + i * 10 + int(bt * 2)),
                           "bandpass", 5200, q=0.8)
            burst *= np.exp(-t_axis(0.06) * 70)
            add_at(x, 0.045 * burst, at + bt * beat, wrap=True)

    # sparse melody over bars 5-8: (bar, beat-in-bar, midi)
    melody = [
        (4, 0.0, 76), (4, 2.0, 72),
        (5, 1.0, 74), (5, 3.0, 71),
        (6, 0.0, 72), (6, 2.5, 69),
        (7, 1.0, 71), (7, 3.0, 74),
    ]
    for b, bt, m in melody:
        add_at(x, 0.22 * pluck(midi_freq(m), dur=1.2, decay=3.0),
               b * bar + bt * beat, wrap=True)

    return normalize(x, 0.80)


# ----------------------------------------------------------------- output

# name -> (generator, looping, group, gain)
SOUNDS = {
    "sfx_click":  (sfx_click,  0, "sfx",   0.55),
    "sfx_select": (sfx_select, 0, "sfx",   0.60),
    "sfx_place":  (sfx_place,  0, "sfx",   0.85),
    "sfx_refuse": (sfx_refuse, 0, "sfx",   0.65),
    "sfx_undo":   (sfx_undo,   0, "sfx",   0.55),
    "sfx_rotate": (sfx_rotate, 0, "sfx",   0.50),
    "sfx_tick":   (sfx_tick,   0, "sfx",   0.50),
    "sfx_win":    (sfx_win,    0, "sfx",   0.80),
    "sfx_lose":   (sfx_lose,   0, "sfx",   0.65),
    "bgm_menu":   (bgm_menu,   1, "music", 0.50),
    "bgm_game":   (bgm_game,   1, "music", 0.50),
}


def write_wav(path, x):
    pcm = np.clip(np.round(x * 32767), -32768, 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


def main():
    WAV_DIR.mkdir(parents=True, exist_ok=True)
    print(f"{'sound':12s} {'dur(s)':>7s} {'rate':>6s} {'peak':>6s} "
          f"{'rms':>7s}  loop-seam")
    for name, (gen, looping, group, gain) in SOUNDS.items():
        x = gen()
        peak = float(np.max(np.abs(x)))
        rms = float(np.sqrt(np.mean(x ** 2)))
        assert peak <= 0.90, f"{name} clips: peak {peak}"
        assert rms > 0.005, f"{name} is (near-)silent: rms {rms}"
        write_wav(WAV_DIR / f"{name}.wav", x)
        (SOUND_DIR / f"{name}.sound").write_text(
            f'sound: "/sounds/wav/{name}.wav"\n'
            f"looping: {looping}\n"
            f'group: "{group}"\n'
            f"gain: {gain}\n"
            f"pan: 0.0\n"
            f"speed: 1.0\n"
        )
        seam = ""
        if looping:
            # Waveform continuity where the loop wraps: the step across
            # the seam should look like an ordinary in-file sample step,
            # and the slope should not kink.
            steps = np.abs(np.diff(x))
            seam_step = abs(float(x[0] - x[-1]))
            kink = abs(float((x[1] - x[0]) - (x[-1] - x[-2])))
            seam = (f"step={seam_step:.5f} (file max {steps.max():.5f}, "
                    f"p99.9 {np.percentile(steps, 99.9):.5f}) kink={kink:.5f}")
            assert seam_step < 0.05, f"{name} seam step too big: {seam_step}"
            assert kink < 0.05, f"{name} seam kink too big: {kink}"
        print(f"{name:12s} {len(x) / SR:7.2f} {SR:6d} {peak:6.3f} "
              f"{rms:7.4f}  {seam}")

    blocks = ['components {\n  id: "audio_manager"\n'
              '  component: "/audio/audio.script"\n}']
    for name in SOUNDS:
        blocks.append(f'components {{\n  id: "{name}"\n'
                      f'  component: "/sounds/{name}.sound"\n}}')
    (SOUND_DIR / "sounds.go").write_text("\n".join(blocks) + "\n")
    print(f"\nWrote {len(SOUNDS)} wav + {len(SOUNDS)} .sound + sounds.go "
          f"under {SOUND_DIR}")


if __name__ == "__main__":
    main()
