#!/usr/bin/env python3
"""Flue Season - all art generated with PIL code only. Deterministic.

Run:  python3 tools/make_art.py
Outputs PNGs into ../art/ plus art/atlas.atlas
Palette: dusk teal/indigo -> warm orange horizon, clay terracotta,
cream mortar, teal glaze accents. Playground at dusk, Philippines.
"""
import math
import os
import random

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ART = os.path.join(ROOT, "art")
FONT_SERIF = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"
FONT_SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

# ---- palette -------------------------------------------------------------
INDIGO   = (23, 34, 74)
DEEPTEAL = (18, 58, 74)
TEAL     = (31, 122, 114)
TEAL_LT  = (62, 172, 158)
DUSK_PUR = (88, 62, 102)
EMBER    = (242, 140, 74)
AMBER    = (255, 179, 107)
SUNCORE  = (255, 214, 140)
TERRA    = (193, 102, 62)
TERRA_DK = (138, 63, 38)
TERRA_XD = (94, 42, 26)
CREAM    = (247, 232, 200)
CREAM_DK = (226, 203, 164)
CLAY_LT  = (235, 205, 180)   # brick base: light so game tinting works
DARK     = (38, 24, 30)
HOLE_IN  = (30, 18, 20)
STONE    = (110, 128, 148)
STONE_DK = (78, 94, 114)
STONE_LT = (148, 164, 182)
GOLD     = (245, 183, 49)
GREEN    = (62, 168, 92)


def rng(name):
    return random.Random("flue-season-" + name)


def canvas(w, h, ss=4):
    """Supersampled transparent canvas; returns (img, draw, scale)."""
    img = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
    return img, ImageDraw.Draw(img), ss


def finish(img, w, h):
    if img.size != (w, h):
        img = img.resize((w, h), Image.LANCZOS)
    return img


def overlay(img, fn):
    """Draw semi-transparent shapes on an overlay and alpha-composite.

    ImageDraw on RGBA replaces pixels (incl. alpha); this helper blends.
    fn(draw, overlay_img) draws onto the overlay.
    """
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
    fn(ImageDraw.Draw(ov), ov)
    img.alpha_composite(ov)
    return img


def lerp(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def vgradient(w, h, stops):
    """stops: list of (pos0..1, rgb). Returns RGBA image."""
    img = Image.new("RGBA", (w, h))
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(1, h - 1)
        for i in range(len(stops) - 1):
            p0, c0 = stops[i]
            p1, c1 = stops[i + 1]
            if p0 <= t <= p1:
                col = lerp(c0, c1, (t - p0) / max(1e-6, p1 - p0))
                break
        else:
            col = stops[-1][1]
        d.line([(0, y), (w, y)], fill=col + (255,))
    return img


def speckle(img, r, box, n, colors, rmin=1, rmax=3, alpha=(40, 110)):
    x0, y0, x1, y1 = box
    def fn(d, _ov):
        for _ in range(n):
            x = r.uniform(x0, x1)
            y = r.uniform(y0, y1)
            rad = r.uniform(rmin, rmax)
            c = r.choice(colors)
            d.ellipse([x - rad, y - rad, x + rad, y + rad],
                      fill=c + (r.randint(*alpha),))
    overlay(img, fn)


def soft_blob(size, color, peak_alpha=200):
    """Soft round puff: filled ellipse mask, gaussian blurred."""
    m = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(m)
    pad = size * 0.16
    d.ellipse([pad, pad, size - pad, size - pad], fill=peak_alpha)
    m = m.filter(ImageFilter.GaussianBlur(size * 0.14))
    out = Image.new("RGBA", (size, size), color + (0,))
    out.putalpha(m)
    return out


def rounded(d, box, rad, **kw):
    d.rounded_rectangle(box, radius=rad, **kw)


# ---- background ----------------------------------------------------------
def make_background():
    W, H = 1136, 640
    img = vgradient(W, H, [
        (0.00, (16, 30, 66)),     # indigo top
        (0.30, DEEPTEAL),
        (0.55, (58, 74, 102)),
        (0.72, DUSK_PUR),
        (0.86, (206, 106, 70)),
        (1.00, (150, 74, 52)),
    ])
    r = rng("background")

    # stars in the upper sky (sparse, dim)
    def stars(d, _):
        for _ in range(130):
            x = r.uniform(0, W)
            y = r.uniform(0, 300) ** 1.0
            a = int(160 * (1 - y / 340))
            rad = r.uniform(0.7, 1.9)
            d.ellipse([x - rad, y - rad, x + rad, y + rad],
                      fill=(255, 240, 210, max(0, a)))
    overlay(img, stars)

    # low sun + glow, far right at the horizon (edge, not behind the grid)
    sun_x, sun_y, sun_r = 1046, 512, 58
    for rad, a in [(210, 36), (150, 52), (105, 70)]:
        glow = soft_blob(rad * 2, AMBER, a)
        img.alpha_composite(glow, (sun_x - rad, sun_y - rad))
    d = ImageDraw.Draw(img)
    d.ellipse([sun_x - sun_r, sun_y - sun_r, sun_x + sun_r, sun_y + sun_r],
              fill=SUNCORE + (255,))
    d.ellipse([sun_x - sun_r, sun_y - sun_r, sun_x + sun_r, sun_y + sun_r],
              outline=EMBER + (255,), width=4)

    # horizontal dusk cloud bands (translucent, calm)
    cloud_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    cd = ImageDraw.Draw(cloud_layer)
    bands = [(64, 15, (44, 66, 110), 66), (122, 12, (66, 84, 124), 58),
             (188, 14, (112, 88, 124), 54), (262, 12, (164, 106, 106), 48),
             (336, 13, (210, 126, 92), 44), (412, 11, (236, 150, 94), 40),
             (472, 10, (246, 168, 104), 36)]
    for cy, th, col, a in bands:
        x = -80
        while x < W + 80:
            seg = r.uniform(190, 420)
            yy = cy + r.uniform(-7, 7)
            cd.rounded_rectangle([x, yy - th / 2, x + seg, yy + th / 2],
                                 radius=th / 2, fill=col + (a,))
            x += seg + r.uniform(70, 220)
    img.alpha_composite(cloud_layer.filter(ImageFilter.GaussianBlur(7)))

    d = ImageDraw.Draw(img)
    sil = (26, 28, 52, 255)        # silhouette indigo
    sil2 = (36, 34, 62, 255)

    # distant rooftops along horizon (low, mostly toward the edges)
    roofs = [(-20, 500, 150, 560), (120, 518, 250, 560), (880, 512, 990, 560),
             (970, 492, 1160, 560), (240, 532, 360, 560), (760, 534, 880, 560)]
    for (x0, ytop, x1, ybot) in roofs:
        d.rectangle([x0, ytop + 22, x1, ybot], fill=sil)
        d.polygon([(x0 - 8, ytop + 24), ((x0 + x1) / 2, ytop), (x1 + 8, ytop + 24)],
                  fill=sil)
    # tiny lit windows on the edge houses only
    def windows(d, _):
        for (wx, wy) in [(40, 528), (92, 534), (1006, 522), (1078, 528), (1120, 540)]:
            d.rectangle([wx, wy, wx + 11, wy + 14], fill=(255, 196, 110, 210))
    overlay(img, windows)

    # palm silhouettes hugging the left and right edges
    def palm(base_x, top_x, top_y, flip):
        pts = []
        for i in range(21):
            t = i / 20
            x = base_x + (top_x - base_x) * t + flip * 26 * t * t
            y = 640 + (top_y - 640) * t
            pts.append((x, y))
        for i in range(len(pts) - 1):
            d.line([pts[i], pts[i + 1]], fill=sil, width=int(17 - 8 * i / len(pts)))
        cx, cy = pts[-1]
        for ang in (-172, -148, -124, -100, -76, -52, -28, -4):
            a = math.radians(ang if flip > 0 else 180 - ang)
            for off in (-5, 0, 5):
                frond = []
                for i in range(17):
                    t = i / 16
                    frond.append((cx + math.cos(a) * 112 * t,
                                  cy + off * t + math.sin(a) * 66 * t + 70 * t * t))
                d.line(frond, fill=sil, width=5)
        d.ellipse([cx - 11, cy - 4, cx + 11, cy + 16], fill=sil)
    palm(-14, 34, 118, 1)
    palm(1152, 1104, 96, -1)


    # ground strip
    gnd = vgradient(W, 92, [(0.0, (74, 48, 52)), (1.0, (42, 30, 40))])
    img.alpha_composite(gnd, (0, H - 92))
    d = ImageDraw.Draw(img)
    d.line([(0, H - 92), (W, H - 92)], fill=(255, 170, 110, 255), width=3)
    speckle(img, r, (0, H - 88, W, H - 4), 260,
            [(120, 84, 70), (60, 44, 48), (150, 104, 80)], 0.8, 2.0, (34, 78))

    # CALM WASH over gameplay zones: wall grid (x40..780, PIL y50..560)
    # and tray panel (x780..1136). Darkens + cools so bricks read on top.
    def wash(d, _):
        d.rounded_rectangle([26, 40, 794, 574], radius=26, fill=(14, 26, 48, 118))
        d.rounded_rectangle([792, 40, 1122, 574], radius=26, fill=(14, 26, 48, 96))
    overlay(img, wash)
    def wash_rim(d, _):
        d.rounded_rectangle([26, 40, 794, 574], radius=26,
                            outline=(247, 232, 200, 26), width=2)
        d.rounded_rectangle([792, 40, 1122, 574], radius=26,
                            outline=(247, 232, 200, 22), width=2)
    overlay(img, wash_rim)

    # playground foreground silhouettes, bottom corners (in front of wash)
    d = ImageDraw.Draw(img)
    fg = (20, 20, 40, 255)
    # swing frame bottom-right, cropped by the frame edge
    d.line([(1032, 640), (1088, 512)], fill=fg, width=9)
    d.line([(1144, 640), (1088, 512)], fill=fg, width=9)
    d.line([(1052, 512), (1136, 512)], fill=fg, width=9)
    for chain_x in (1096, 1124):
        d.line([(chain_x, 512), (chain_x, 578)], fill=fg, width=3)
    d.rectangle([1090, 578, 1130, 587], fill=fg)
    # slide bottom-left, cropped
    d.polygon([(-4, 640), (86, 640), (86, 566), (66, 566), (-4, 622)], fill=fg)
    d.line([(66, 566), (66, 640)], fill=fg, width=8)
    d.line([(48, 592), (66, 592)], fill=fg, width=5)
    d.line([(48, 616), (66, 616)], fill=fg, width=5)

    # subtle all-over grain
    speckle(img, r, (0, 0, W, H), 900, [(255, 235, 200), (10, 16, 36)],
            0.6, 1.4, (14, 34))
    return img


# ---- title ---------------------------------------------------------------
def make_title():
    W, H = 720, 170
    ss = 3
    img, d, s = canvas(W, H, ss)
    text = "FLUE SEASON"
    size = 96
    while size > 30:
        font = ImageFont.truetype(FONT_SERIF, size * s)
        bb = d.textbbox((0, 0), text, font=font, stroke_width=3 * s)
        if bb[2] - bb[0] <= (W - 70) * s:
            break
        size -= 2
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    x = (W * s - tw) / 2 - bb[0]
    y = 20 * s - bb[1]
    # terracotta drop shadow, then dark outline, then cream face
    d.text((x + 5 * s, y + 6 * s), text, font=font, fill=TERRA_DK + (255,),
           stroke_width=3 * s, stroke_fill=TERRA_DK + (255,))
    d.text((x, y), text, font=font, fill=CREAM + (255,),
           stroke_width=3 * s, stroke_fill=(58, 32, 34, 255))

    # brick-course underline with a teal glaze accent brick
    uy = (20 + th / s + 14) * s
    bw, bh, gap = 52 * s, 20 * s, 7 * s
    total = 9 * bw + 8 * gap
    bx = (W * s - total) / 2
    for i in range(9):
        col = TEAL if i == 4 else (TERRA if i % 2 == 0 else (176, 88, 54))
        off = 0 if i % 2 == 0 else 0
        rounded(d, [bx + i * (bw + gap), uy + off, bx + i * (bw + gap) + bw, uy + bh],
                5 * s, fill=col + (255,), outline=TERRA_XD + (255,), width=2 * s)
        d.line([(bx + i * (bw + gap) + 8 * s, uy + 5 * s),
                (bx + i * (bw + gap) + bw - 8 * s, uy + 5 * s)],
               fill=(255, 255, 255, 90), width=2 * s)

    # smoke curl rising from above the second letter area
    img = finish(img, W, H)
    for (cx, cy, rad, a) in [(192, 16, 13, 105), (208, 8, 9, 80), (226, 4, 6, 55)]:
        img.alpha_composite(soft_blob(rad * 2, (240, 238, 242), a), (cx - rad, cy - rad))
    return img


# ---- 96px wall cells -----------------------------------------------------
def cell_base(d, s, mortar=CREAM):
    rounded(d, [1 * s, 1 * s, 95 * s, 95 * s], 10 * s, fill=mortar + (255,))
    rounded(d, [1 * s, 1 * s, 95 * s, 95 * s], 10 * s,
            outline=CREAM_DK + (255,), width=2 * s)


def make_brick():
    W = H = 96
    img, d, s = canvas(W, H)
    cell_base(d, s)
    # clay face (light, tint-friendly)
    rounded(d, [8 * s, 8 * s, 88 * s, 88 * s], 8 * s, fill=CLAY_LT + (255,))
    # bevel: light top/left, shade bottom/right
    d.line([(14 * s, 11 * s), (82 * s, 11 * s)], fill=(252, 238, 220, 255), width=4 * s)
    d.line([(11 * s, 14 * s), (11 * s, 82 * s)], fill=(250, 234, 214, 255), width=4 * s)
    d.line([(14 * s, 85 * s), (82 * s, 85 * s)], fill=(196, 158, 126, 255), width=4 * s)
    d.line([(85 * s, 14 * s), (85 * s, 82 * s)], fill=(202, 166, 134, 255), width=4 * s)
    # inner pressed panel
    rounded(d, [20 * s, 20 * s, 76 * s, 76 * s], 6 * s,
            fill=(222, 180, 146, 255), outline=(192, 148, 112, 255), width=2 * s)
    # stamped dot pattern (3x3, faint) + centre diamond stamp
    for gy in (32, 48, 64):
        for gx in (32, 48, 64):
            if gx == 48 and gy == 48:
                continue
            d.ellipse([(gx - 3) * s, (gy - 3) * s, (gx + 3) * s, (gy + 3) * s],
                      fill=(196, 152, 114, 255))
    d.polygon([(48 * s, 39 * s), (57 * s, 48 * s), (48 * s, 57 * s), (39 * s, 48 * s)],
              outline=(178, 132, 96, 255), width=3 * s)
    d.ellipse([45 * s, 45 * s, 51 * s, 51 * s], fill=(178, 132, 96, 255))
    img = finish(img, W, H)
    speckle(img, rng("brick"), (10, 10, 86, 86), 150,
            [(214, 178, 146), (246, 224, 196), (196, 158, 126)], 0.6, 1.4, (36, 80))
    return img


def jagged_poly(r, cx, cy, rad, n=18, jitter=0.16):
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n
        rr = rad * (1 + r.uniform(-jitter, jitter))
        # squash toward a square-ish hole
        pts.append((cx + math.cos(a) * rr, cy + math.sin(a) * rr))
    return pts


def make_hole():
    W = H = 96
    r = rng("hole")
    img, d, s = canvas(W, H)
    cell_base(d, s)
    # broken terracotta ring (jagged), then dark interior (jagged, smaller)
    ring = [(x * s, y * s) for x, y in jagged_poly(r, 48, 48, 40, 20, 0.10)]
    d.polygon(ring, fill=(168, 92, 58, 255))
    ring2 = [(x * s, y * s) for x, y in jagged_poly(r, 48, 48, 35, 20, 0.12)]
    d.polygon(ring2, fill=(120, 64, 42, 255))
    inner = [(x * s, y * s) for x, y in jagged_poly(r, 48, 49, 30, 18, 0.10)]
    d.polygon(inner, fill=HOLE_IN + (255,))
    # depth: darker core, faint warm bounce at the bottom
    d.ellipse([30 * s, 30 * s, 66 * s, 64 * s], fill=(18, 10, 14, 255))
    def bounce(dd, _):
        dd.pieslice([26 * s, 44 * s, 70 * s, 82 * s], 15, 165,
                    fill=(150, 80, 50, 90))
    overlay(img, bounce)
    # rubble chunks along the bottom edge + cracks in the mortar
    for (x, y, rad) in [(30, 74, 5), (42, 78, 4), (56, 77, 5), (66, 72, 4), (24, 64, 3)]:
        d.polygon([(x * s + dx * s, y * s + dy * s)
                   for dx, dy in [(-rad, rad * 0.6), (-rad * 0.4, -rad), (rad, -rad * 0.3), (rad * 0.7, rad * 0.7)]],
                  fill=(186, 120, 80, 255), outline=TERRA_XD + (255,))
    for pts in [[(8, 20), (16, 28), (14, 38)], [(88, 16), (80, 26), (84, 36)],
                [(12, 84), (20, 76), (30, 78)]]:
        d.line([(x * s, y * s) for x, y in pts], fill=(190, 160, 122, 255), width=2 * s)
    img = finish(img, W, H)
    speckle(img, r, (4, 4, 92, 92), 110, [(200, 168, 130), (150, 96, 62)],
            0.6, 1.6, (40, 100))
    return img


def make_stone():
    W = H = 96
    r = rng("stone")
    img, d, s = canvas(W, H)
    rounded(d, [1 * s, 1 * s, 95 * s, 95 * s], 10 * s, fill=(196, 198, 196, 255))
    rounded(d, [7 * s, 7 * s, 89 * s, 89 * s], 8 * s, fill=STONE + (255,))
    # facets
    d.polygon([(7 * s, 7 * s), (52 * s, 7 * s), (40 * s, 34 * s), (7 * s, 44 * s)],
              fill=STONE_LT + (255,))
    d.polygon([(52 * s, 7 * s), (89 * s, 7 * s), (89 * s, 40 * s), (40 * s, 34 * s)],
              fill=(126, 144, 164, 255))
    d.polygon([(7 * s, 44 * s), (40 * s, 34 * s), (58 * s, 62 * s), (30 * s, 89 * s), (7 * s, 89 * s)],
              fill=(96, 114, 134, 255))
    d.polygon([(89 * s, 40 * s), (89 * s, 89 * s), (30 * s, 89 * s), (58 * s, 62 * s)],
              fill=STONE_DK + (255,))
    # bevel light/shade
    d.line([(13 * s, 10 * s), (83 * s, 10 * s)], fill=(196, 210, 224, 255), width=4 * s)
    d.line([(13 * s, 86 * s), (83 * s, 86 * s)], fill=(58, 72, 90, 255), width=4 * s)
    # cracks
    for pts in [[(24, 18), (34, 32), (30, 46), (40, 58)],
                [(70, 22), (62, 38), (70, 52)],
                [(34, 32), (48, 28)]]:
        d.line([(x * s, y * s) for x, y in pts], fill=(52, 64, 80, 255), width=2 * s)
    # chisel pits
    for (x, y) in [(22, 66), (74, 70), (52, 46), (82, 30), (18, 30)]:
        d.ellipse([(x - 3) * s, (y - 2) * s, (x + 3) * s, (y + 2) * s],
                  fill=(70, 86, 104, 255))
    img = finish(img, W, H)
    speckle(img, r, (9, 9, 87, 87), 190, [(160, 176, 194), (84, 100, 120), (200, 212, 224)],
            0.6, 1.8, (50, 120))
    return img


def arch_box(cx, top, half_w, bottom):
    return [cx - half_w, top, cx + half_w, top + 2 * half_w], bottom


def draw_arch(d, cx, top, half_w, bottom, **kw):
    """Arched opening: semicircle top + straight sides."""
    d.pieslice([cx - half_w, top, cx + half_w, top + 2 * half_w], 180, 360, **kw)
    d.rectangle([cx - half_w, top + half_w, cx + half_w, bottom], **kw)


def make_flue():
    W = H = 96
    img, d, s = canvas(W, H)
    cell_base(d, s)
    # teal glaze tile field so it never reads as a plain hole
    rounded(d, [8 * s, 8 * s, 88 * s, 88 * s], 8 * s, fill=(44, 128, 120, 255))
    for gx in (28, 48, 68):  # glaze tile seams
        d.line([(gx * s, 10 * s), (gx * s, 86 * s)], fill=(30, 102, 96, 255), width=2 * s)
    for gy in (28, 48, 68):
        d.line([(10 * s, gy * s), (86 * s, gy * s)], fill=(30, 102, 96, 255), width=2 * s)
    d.line([(14 * s, 11 * s), (82 * s, 11 * s)], fill=TEAL_LT + (255,), width=3 * s)
    # warm glow rim: concentric arches, ember -> amber -> dark opening
    draw_arch(d, 48 * s, 16 * s, 27 * s, 84 * s, fill=EMBER + (255,))
    draw_arch(d, 48 * s, 20 * s, 23 * s, 84 * s, fill=AMBER + (255,))
    draw_arch(d, 48 * s, 24 * s, 19 * s, 84 * s, fill=(44, 22, 24, 255))
    # ember glow inside the bottom of the vent
    def ember(dd, _):
        dd.ellipse([34 * s, 62 * s, 62 * s, 86 * s], fill=(255, 140, 60, 150))
        dd.ellipse([40 * s, 70 * s, 56 * s, 86 * s], fill=(255, 190, 100, 170))
    overlay(img, ember)
    # three vent slits across the arch (bright = open)
    for i, yy in enumerate((46, 56, 66)):
        wdt = (15, 17, 17)[i]
        rounded(d, [(48 - wdt) * s, yy * s, (48 + wdt) * s, (yy + 4) * s],
                2 * s, fill=(255, 205, 140, 255))
    img = finish(img, W, H)
    # smoke wisp curling up out of the arch
    for (cx, cy, rad, a) in [(48, 15, 12, 200), (56, 8, 9, 155), (66, 5, 6, 110)]:
        img.alpha_composite(soft_blob(rad * 2, (242, 240, 244), a), (cx - rad, cy - rad))
    speckle(img, rng("flue"), (10, 10, 86, 86), 120, [(90, 190, 176), (24, 92, 86)],
            0.6, 1.4, (40, 90))
    return img


# ---- small transparent sprites -------------------------------------------
def make_smoke():
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    for (cx, cy, rad, a) in [(32, 38, 24, 150), (20, 30, 16, 130),
                             (44, 28, 17, 130), (32, 20, 15, 110)]:
        img.alpha_composite(soft_blob(rad * 2, (238, 236, 240), a), (cx - rad, cy - rad))
    return img


def make_particle():
    img = soft_blob(32, (255, 244, 220), 255)
    core = soft_blob(16, (255, 255, 255), 255)
    img.alpha_composite(core, (8, 8))
    return img


def make_star():
    W = H = 72
    img, d, s = canvas(W, H)
    cx, cy, R, r_in = 36, 37, 32, 13.5
    pts = []
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        rad = R if i % 2 == 0 else r_in
        pts.append(((cx + rad * math.cos(a)) * s, (cy + rad * math.sin(a)) * s))
    d.polygon(pts, fill=GOLD + (255,), outline=(146, 92, 20, 255), width=3 * s)
    # inner highlight facet
    d.polygon([(cx * s, (cy - 20) * s), ((cx + 8) * s, (cy - 4) * s),
               (cx * s, (cy + 4) * s), ((cx - 8) * s, (cy - 4) * s)],
              fill=(255, 214, 110, 255))
    d.ellipse([(cx - 4) * s, (cy - 6) * s, (cx + 4) * s, (cy + 2) * s],
              fill=(255, 232, 160, 255))
    return finish(img, W, H)


def make_lock():
    W, H = 48, 64
    img, d, s = canvas(W, H)
    # shackle
    d.arc([10 * s, 4 * s, 38 * s, 40 * s], 180, 360, fill=(150, 162, 178, 255), width=7 * s)
    d.line([(13 * s, 22 * s), (13 * s, 32 * s)], fill=(150, 162, 178, 255), width=7 * s)
    d.line([(35 * s, 22 * s), (35 * s, 32 * s)], fill=(150, 162, 178, 255), width=7 * s)
    # body
    rounded(d, [5 * s, 28 * s, 43 * s, 61 * s], 7 * s,
            fill=(214, 150, 62, 255), outline=(146, 92, 32, 255), width=3 * s)
    d.line([(10 * s, 33 * s), (38 * s, 33 * s)], fill=(245, 196, 110, 255), width=3 * s)
    # keyhole
    d.ellipse([19 * s, 38 * s, 29 * s, 48 * s], fill=(84, 52, 24, 255))
    d.polygon([(21 * s, 45 * s), (27 * s, 45 * s), (29 * s, 56 * s), (19 * s, 56 * s)],
              fill=(84, 52, 24, 255))
    return finish(img, W, H)


def make_check():
    W = H = 48
    img, d, s = canvas(W, H)
    d.ellipse([2 * s, 2 * s, 46 * s, 46 * s], fill=GREEN + (255,),
              outline=(36, 116, 62, 255), width=3 * s)
    d.ellipse([6 * s, 5 * s, 42 * s, 30 * s], fill=(96, 196, 124, 255))
    d.line([(14 * s, 25 * s), (21 * s, 33 * s), (35 * s, 15 * s)],
           fill=(255, 255, 255, 255), width=6 * s, joint="curve")
    return finish(img, W, H)


def make_sun():
    W = H = 96
    img, d, s = canvas(W, H)
    cx = cy = 48
    # rays
    for i in range(12):
        a = 2 * math.pi * i / 12
        r0, r1 = 30, 44 if i % 2 == 0 else 39
        wdt = 0.10
        pts = [((cx + r0 * math.cos(a - wdt)) * s, (cy + r0 * math.sin(a - wdt)) * s),
               ((cx + r1 * math.cos(a)) * s, (cy + r1 * math.sin(a)) * s),
               ((cx + r0 * math.cos(a + wdt)) * s, (cy + r0 * math.sin(a + wdt)) * s)]
        d.polygon(pts, fill=EMBER + (255,))
    d.ellipse([(cx - 29) * s, (cy - 29) * s, (cx + 29) * s, (cy + 29) * s],
              fill=(255, 196, 96, 255), outline=(214, 112, 52, 255), width=3 * s)
    d.ellipse([(cx - 21) * s, (cy - 21) * s, (cx + 21) * s, (cy + 21) * s],
              fill=SUNCORE + (255,))
    d.ellipse([(cx - 13) * s, (cy - 16) * s, (cx + 2) * s, (cy - 2) * s],
              fill=(255, 238, 196, 255))
    return finish(img, W, H)


def draw_loaf(d, s, cx, cy, w, h):
    """Golden loaf centred at cx,cy with cream scoring slashes."""
    d.ellipse([(cx - w / 2) * s, (cy - h / 2) * s, (cx + w / 2) * s, (cy + h / 2) * s],
              fill=(196, 126, 62, 255), outline=(140, 84, 40, 255), width=max(1, int(2 * s)))
    d.pieslice([(cx - w / 2 + 4) * s, (cy - h / 2) * s,
                (cx + w / 2 - 4) * s, (cy + h / 2 - 6) * s], 180, 360,
               fill=(222, 160, 92, 255))
    for i in range(3):
        sx = cx - w * 0.26 + i * w * 0.26
        d.line([(sx * s, (cy - h * 0.30) * s), ((sx + w * 0.13) * s, (cy - h * 0.05) * s)],
               fill=(250, 228, 186, 255), width=max(1, int(3.4 * s)))


def make_bread():
    W, H = 96, 64
    img, d, s = canvas(W, H)
    draw_loaf(d, s, 48, 34, 84, 50)
    img = finish(img, W, H)
    speckle(img, rng("bread"), (12, 14, 84, 52), 90, [(170, 104, 52), (240, 196, 140)],
            0.6, 1.4, (50, 110))
    return img


# ---- oven diorama --------------------------------------------------------
def make_oven():
    W, H = 420, 340
    r = rng("oven")
    img, d, s = canvas(W, H, ss=3)

    # ground shadow
    def shadow(dd, _):
        dd.ellipse([30 * s, 292 * s, 392 * s, 332 * s], fill=(30, 22, 34, 110))
    overlay(img, shadow)

    # stacked bricks, left
    for i, (bx, by) in enumerate([(28, 272), (28, 248), (36, 224), (96, 272), (96, 248)]):
        col = [TERRA, (176, 88, 54), TERRA, (204, 118, 72), (176, 88, 54)][i]
        rounded(d, [bx * s, by * s, (bx + 64) * s, (by + 24) * s], 5 * s,
                fill=col + (255,), outline=TERRA_XD + (255,), width=2 * s)
        d.line([((bx + 6) * s, (by + 5) * s), ((bx + 58) * s, (by + 5) * s)],
               fill=(255, 220, 190, 160), width=2 * s)

    # oven base platform (stone slab)
    rounded(d, [118 * s, 272 * s, 372 * s, 308 * s], 8 * s,
            fill=STONE_DK + (255,), outline=(52, 64, 80, 255), width=3 * s)
    d.line([(128 * s, 280 * s), (362 * s, 280 * s)], fill=STONE_LT + (255,), width=3 * s)
    for gx in (180, 245, 310):
        d.line([(gx * s, 276 * s), (gx * s, 304 * s)], fill=(58, 72, 90, 255), width=2 * s)

    # dome body
    dome = [128 * s, 66 * s, 362 * s, 300 * s]
    d.pieslice(dome, 180, 360, fill=TERRA + (255,))
    d.rectangle([128 * s, 183 * s, 362 * s, 276 * s], fill=TERRA + (255,))
    # dome shading: warm light upper-left, shade lower-right
    def shade(dd, _):
        dd.pieslice([128 * s, 66 * s, 330 * s, 286 * s], 180, 320,
                    fill=(255, 196, 140, 70))
        dd.rectangle([300 * s, 150 * s, 362 * s, 276 * s], fill=(94, 42, 26, 80))
    overlay(img, shade)
    d = ImageDraw.Draw(img)
    # brick courses following the dome (arcs) + vertical joints
    for k, inset in enumerate((18, 44, 70, 96)):
        box = [(128 + inset) * s, (66 + inset * 0.9) * s,
               (362 - inset) * s, (300 - inset * 0.4) * s]
        d.arc(box, 185, 355, fill=CREAM_DK + (255,), width=3 * s)
    for yy in (196, 222, 248):
        d.line([(132 * s, yy * s), (358 * s, yy * s)], fill=CREAM_DK + (255,), width=3 * s)
    for yy, off in ((183, 0), (209, 26), (235, 0), (261, 26)):
        for gx in range(160 + off, 350, 52):
            d.line([(gx * s, yy * s), (gx * s, (yy + 13) * s)],
                   fill=CREAM_DK + (255,), width=3 * s)
    # teal glaze band around the dome base
    d.rectangle([128 * s, 256 * s, 362 * s, 272 * s], fill=TEAL + (255,))
    for gx in range(152, 362, 30):
        d.line([(gx * s, 256 * s), (gx * s, 272 * s)], fill=(24, 92, 86, 255), width=2 * s)
    d.line([(128 * s, 258 * s), (362 * s, 258 * s)], fill=TEAL_LT + (255,), width=2 * s)
    # dome outline
    d.arc(dome, 180, 360, fill=TERRA_XD + (255,), width=4 * s)
    d.line([(128 * s, 183 * s), (128 * s, 276 * s)], fill=TERRA_XD + (255,), width=4 * s)
    d.line([(362 * s, 183 * s), (362 * s, 276 * s)], fill=TERRA_XD + (255,), width=4 * s)

    # chimney on the dome, upper right
    rounded(d, [292 * s, 34 * s, 332 * s, 104 * s], 6 * s,
            fill=(176, 88, 54, 255), outline=TERRA_XD + (255,), width=3 * s)
    for yy in (56, 78):
        d.line([(294 * s, yy * s), (330 * s, yy * s)], fill=CREAM_DK + (255,), width=3 * s)
    rounded(d, [286 * s, 24 * s, 338 * s, 42 * s], 6 * s,
            fill=TEAL + (255,), outline=(24, 92, 86, 255), width=3 * s)
    d.ellipse([296 * s, 27 * s, 328 * s, 39 * s], fill=(44, 26, 28, 255))

    # arched mouth with fire glow
    draw_arch(d, 245 * s, 150 * s, 62 * s, 272 * s, fill=CREAM + (255,))
    draw_arch(d, 245 * s, 158 * s, 54 * s, 272 * s, fill=(58, 30, 30, 255))
    draw_arch(d, 245 * s, 166 * s, 46 * s, 272 * s, fill=(34, 18, 20, 255))
    glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([202 * s, 208 * s, 288 * s, 280 * s], fill=(255, 130, 50, 175))
    gd.ellipse([218 * s, 228 * s, 272 * s, 280 * s], fill=(255, 190, 90, 195))
    glow = glow.filter(ImageFilter.GaussianBlur(7 * s))
    mask = Image.new("L", img.size, 0)
    draw_arch(ImageDraw.Draw(mask), 245 * s, 166 * s, 46 * s, 272 * s, fill=255)
    glow.putalpha(ImageChops.multiply(glow.getchannel("A"), mask))
    img.alpha_composite(glow)
    d = ImageDraw.Draw(img)
    # logs
    for (x0, y0, x1, y1) in [(214, 262, 252, 250), (276, 262, 240, 250)]:
        d.line([(x0 * s, y0 * s), (x1 * s, y1 * s)], fill=(96, 56, 34, 255), width=9 * s)
    # flames
    for (fx, fh, col) in [(228, 34, (255, 150, 60)), (245, 48, (255, 178, 76)),
                          (262, 32, (255, 150, 60)), (245, 30, (255, 226, 150))]:
        d.polygon([(fx - 11) * s, 258 * s, fx * s, (258 - fh) * s, (fx + 11) * s, 258 * s],
                  fill=col + (255,))
    # sparks
    for (x, y) in [(226, 210), (254, 198), (266, 218)]:
        d.ellipse([(x - 2) * s, (y - 2) * s, (x + 2) * s, (y + 2) * s],
                  fill=(255, 214, 140, 255))

    # bread board with loaves, front right
    rounded(d, [300 * s, 292 * s, 408 * s, 310 * s], 8 * s,
            fill=(150, 102, 62, 255), outline=(104, 68, 40, 255), width=3 * s)
    draw_loaf(d, s, 336, 282, 62, 36)
    draw_loaf(d, s, 382, 286, 52, 30)

    img = finish(img, W, H)
    # smoke curls from the chimney
    for (cx, cy, rad, a) in [(312, 16, 14, 165), (331, 10, 10, 130), (352, 8, 7, 95)]:
        img.alpha_composite(soft_blob(rad * 2, (242, 240, 244), a), (cx - rad, cy - rad))
    speckle(img, r, (130, 80, 360, 270), 260, [(214, 132, 88), (150, 76, 48)],
            0.7, 1.8, (36, 84))
    return img


SPRITES = [
    ("background", make_background, (1136, 640)),
    ("title", make_title, (720, 170)),
    ("brick", make_brick, (96, 96)),
    ("hole", make_hole, (96, 96)),
    ("stone", make_stone, (96, 96)),
    ("flue", make_flue, (96, 96)),
    ("smoke", make_smoke, (64, 64)),
    ("particle", make_particle, (32, 32)),
    ("star", make_star, (72, 72)),
    ("lock", make_lock, (48, 64)),
    ("check", make_check, (48, 48)),
    ("oven", make_oven, (420, 340)),
    ("bread", make_bread, (96, 64)),
    ("sun", make_sun, (96, 96)),
]


def main():
    os.makedirs(ART, exist_ok=True)
    for name, fn, size in SPRITES:
        img = fn()
        assert img.size == size, (name, img.size, size)
        path = os.path.join(ART, name + ".png")
        img.save(path)
        print("%-12s %4dx%-4d %7d bytes" % (name + ".png", size[0], size[1],
                                            os.path.getsize(path)))
    atlas = "".join('images {\n  image: "/art/%s.png"\n}\n' % name
                    for name, _fn, _size in SPRITES)
    with open(os.path.join(ART, "atlas.atlas"), "w") as f:
        f.write(atlas)
    print("atlas.atlas  %d images" % len(SPRITES))


if __name__ == "__main__":
    main()
