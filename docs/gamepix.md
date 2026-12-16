# Flue Season — GamePix conversion notes

GamePix build: `dist/html5/Flue Season/` + upload pack
`dist/gpx-upload/` (zip 4,638,288 bytes, cover 1360x850, icon
256x256, description/instructions/tags). GamePix SDK v3, manual
lifecycle. Flue Season has NO GameDistribution portal entry yet
(game_id was PLACEHOLDER; the GD pack in `dist/gd-upload/` is ready
but unlisted), so the GD lane for this game is just the local pack —
untouched here.

Converted Dec 16, 2026 (owner: "Yes, convert and submit Flue Season
and Inkweather to GamePix"; conversion/verify/pack only in this run,
portal submission is a separate step).

## What the conversion changed (GamePix SDK v3, no native extension)

- `main/gpx.lua` + `tools/inject_gamepix.py`: copied from Offcut
  Alley, then extended with the soundOff/soundOn wiring below (the
  only deviation from the batch-3 verbatim copies). Pure-Lua bridge
  over `html5.run` (`pcall(require, "html5")`, so the game runs
  fully without the SDK). `loaded()` (once: `lifecycle.loading(100)`
  + `loaded()`, sets `window.__gpx_loaded_called=1`), `game_start()`
  (once, sets `window.__gpx_started=1`), `show_interstitial()`
  (fire-and-forget `GamePix.ads.interstitial()`), `happy_moment(kind)`
  / `sad_moment(kind)`, `poll_paused()` (true when `__gpx_paused` or
  `__gpx_hidden` is 1), `poll_sound_off()` (true when
  `__gpx_sound_off` is 1), `sdk_present()`. All calls guarded.
- `main/game.script`: GD listener block (`gd_ads.init` with the
  SDK_GAME_PAUSE / SDK_GAME_START callbacks) removed; NEW `update()`
  added (the game had none) polling `gpx.poll_paused()` once per
  frame and applying ad-pause transitions (mute + `ad_pause` /
  `ad_resume` GUI messages) and polling `gpx.poll_sound_off()` for
  the Player sound toggle; `gpx.show_interstitial()` for the
  pre-roll on first Play tap and on Next Level / NEXT WAVE;
  `gpx.loaded()` in `show_title` (once-only guard inside);
  `gpx.game_start()` in `start_level`;
  `happy_moment("level_complete")` on `ui_level_won`;
  `sad_moment("game_over")` (endless) / `"level_failed"` (normal)
  on `ui_level_lost`. No message rename was needed: the GUI already
  handles `ad_pause` / `ad_resume`.
- `main/gd_ads.lua`: deleted (nothing references it after the
  game.script edit).
- `game.project`: `gamedistribution` removed from
  `[library] include_dirs` (now `audio,tweener,ludobits`) and the
  `[gamedistribution] game_id = PLACEHOLDER` section removed.
- `gamedistribution/` folder moved OUT of the project to sibling
  backup `~/workspace/defold/projects/flue-season-gd-extension/`
  (Defold discovers extensions by scanning for `ext.manifest`;
  removing the game.project lines alone does NOT stop bob from using
  it). The backup holds the extension contents at its top level
  (`api/`, `ext.manifest`, `include/`, `lib/`, `manifests/`, `src/`).
- `tools/inject_gamepix.py`: post-processes the built `index.html` —
  inserts `window.GamePixConfig = { lifecycle: 'manual' }` + the SDK
  script (`https://integration.gamepix.com/sdk/v3/gamepix.sdk.js`) +
  glue JS as the first scripts in `<head>`; glue registers
  pause/resume handlers setting `window.__gpx_paused`, soundOff/
  soundOn handlers setting `window.__gpx_sound_off`, tracks
  visibility in `window.__gpx_hidden`, calls `lifecycle.loading(0)`;
  adds `body{touch-action:none}`; verifies SDK present, sound
  handlers present, and NO GameDistribution residue; idempotent.
  Run after every rebuild.
- Ads: pre-roll interstitial on first Play tap, interstitial on
  Next Level / NEXT WAVE (level complete). Pause during ads is
  automatic (SDK calls our pause handler before the ad, resume
  after); the game also mutes audio while paused. No rewarded ads
  (no reward flow in the game).

## NEW: soundOff/soundOn Player sound toggle

Dec 11 GamePix previews logged the SDK warning "soundOff function
not declared in the game" when toggling sound in the player (all 7
batch-3 games; their own mute worked, the Player toggle did
nothing). The GamePix SDK v3 doc (partners.gamepix.com/sdk/doc/
javascript, appendix "legacy methods without a modern equivalent")
declares the mechanism: `GamePix.events.on('soundOff', fn)` /
`('soundOn', fn)`, `GamePix.soundOff = fn` / `GamePix.soundOn = fn`
(and `GamePix.on.*`) — "Optional audio controls: mute, and restore
audio according to the game's mute setting."

The injector glue now declares ALL forms as idempotent flag setters
(`window.__gpx_sound_off = 1/0`), each in its own try/catch, so
whichever form the Player checks/calls is present and no
"not declared" warning path remains. `main/gpx.lua` exposes
`poll_sound_off()`; `game.script update()` polls it once per frame
(the same flag-poll pattern as ad pause) and applies the change
through `apply_mute()`: effective mute = saved in-game mute OR
Player sound-off OR ad pause OR user pause. The Player toggle is
kept separate (`self.player_muted`) so it never overwrites the
saved mute preference; soundOn restores whatever the game itself
had set, and the GUI SOUND label follows the effective state via
the existing `set_mute` message.

Verified headless in the battery: handlers declared
(`GamePix.soundOff/soundOn` + `GamePix.on.*` all functions),
`GamePix.soundOff()` mutes (muted 0 -> 1), `GamePix.soundOn()`
restores (1 -> 0), the `GamePix.on.*` aliases do the same, no
"soundOff function not declared" warning in console, and the
handlers are still declared after a page reload. NOT proven
headless: the real Player toggle dispatching into these handlers
(local SDK simulation only) — owed in the dashboard preview
play-test, same as the ad fill.

## Vendored addons (kept intact, all pure Lua)

- `audio/` (insality/defold-audio): folder MUST stay named `audio/`
  (`require("audio.audio")` in `main/sfx.lua`); game sounds live in
  `sounds/`. Grouped music/SFX, fades, random brick pitch —
  exercised in verify (mute toggles flip state in play and endless;
  audio not auditioned headless, standing gap).
- `tweener/` (insality/defold-tweener): placement pop + refuse
  shake animations in the GUI — exercised by every placement in
  verify/sweep.
- `ludobits/` (britzl): `ludobits.m.util` clamp in the GUI. The
  addon folder itself is untouched and still in `include_dirs`.

## Audits: save path, banner fix, colon functions (all already clean)

- Save: ALREADY correct before this conversion (newer game):
  `SAVE_FILE = sys.get_save_file("flue_season", "flue_season.save")`
  with `pcall(sys.load, ...)` / `pcall(sys.save, ...)` — no bare
  filename. Proven across an actual page reload two ways: the
  verify battery's save/load check (muted forced to 1, 5s IDBFS
  sync wait, reload reads muted=1; IndexedDB keys
  `["/data/.Defold", "/data/.flue_season",
  "/data/.flue_season/flue_season.save"]`) and the standalone
  `verify/gpx/probe_save.js` (PROBE PASS, muted 0 -> 1 -> reload 1,
  same IndexedDB keys). The GD pack therefore does NOT carry the
  batch-3 save defect for this game.
- The mission banner (2.5s timer) was ALREADY fixed before this
  conversion: the banner node is tracked as `self.banner_node` and
  deleted directly on timer expiry, paused or not (the timer
  decrement runs before the paused gate in the GUI update). Verify
  confirms it: shot 04 shows no banner mid-level after a placement.
- Colon-defined functions: NONE in `main/`
  (`grep 'function [A-Za-z_]*:' main/` empty), so no missing-self
  call site of the Pigeon Post DELIVER kind exists.

## Build (canonical, proven Nov 24, 2026)

From the project dir, with the egress truststore in JAVA_TOOL_OPTIONS:

```
export JAVA_TOOL_OPTIONS="-Djava.net.preferIPv4Stack=true -Djavax.net.ssl.trustStore=$HOME/workspace/tools/egress-truststore.jks -Djavax.net.ssl.trustStorePassword=changeit"
export _JAVA_OPTIONS="-Djava.io.tmpdir=$HOME/workspace/tmp-bob"
~/workspace/defold/run-bob.sh --platform wasm-web --variant release --archive --bundle-output dist/html5 resolve build bundle
python3 tools/inject_gamepix.py "dist/html5/Flue Season"
```

No `--build-server` needed (no native extensions in the GamePix
build; the three vendored addons are pure Lua). The
`resolve build bundle` verbs are REQUIRED. `build/`, `.internal/`
and `dist/html5/` were cleaned before the build (extension removed
— bob's incremental build reuses the cached GD template otherwise).
Engine name for manual load: `FlueSeason` (no space).

## Verify — Chrome LNA lesson (Nov 24, 2026)

Headless Chrome blocks navigation to ANY loopback http origin with
`ERR_BLOCKED_BY_LOCAL_NETWORK_ACCESS_CHECKS`. The working route is
**file://**: load
`file:///.../dist/html5/Flue%20Season/index.html` directly and call
`EngineLoader.load("canvas", "FlueSeason")` manually. The GamePix
SDK script loads fine from file:// (https CDN via the 3129
forwarding proxy — NOTE Dec 16: the forwarder was NOT running at
first and the SDK silently failed to load, `window.GamePix`
undefined; started with `setsid nohup python3
~/workspace/tools/egress-proxy-forward.py &`, after which the SDK
loaded. That aborted run is kept as
`verify/gpx/verify-run0-sdk-proxy-down.log`; its ad checks passed
vacuously with sawPause=false and were NOT counted). Harness:
`verify/verify_gpx.js` (adapted from the GD `verify.js` plus the
GamePix checks: SDK load/API, soundOff/soundOn declared + functional
both alias paths, loaded()/gameStart() flags, pre-roll on first
PLAY, level-complete and endless NEXT interstitials observed with
sawPause, no GD residue, save/load across reload with IndexedDB key
check), full 12-level sweep in `verify/gpx/sweep_gpx.js`, save
probe `verify/gpx/probe_save.js`. WebGL policy file in
`verify/gpx/webgl-policy-all.txt`. Screenshots + results in
`verify/gpx/`.

Verify run 1 (Dec 16, 2026, final build): **62/62 PASS**, no flakes
— GamePix SDK loads, lifecycle/ads/events API, soundOff/soundOn
declared and functional (mute 0 -> 1 -> 0 via both
`GamePix.soundOff()` and `GamePix.on.soundOff()`), no
"not declared" warning, loaded()/gameStart() from Lua, pre-roll +
level-complete (L1->L2) + endless NEXT WAVE interstitials pause then
resume with sawPause=true, no GD residue, no errors; gameplay:
how-to overlay, tap select/rotate/place (3 cells, score 325),
flue-anchor refuse (-15), UNDO, HINT, R restart, pause/mute in
play, autoplay wins L1 at exact 2275 (3 stars, mission met), NEXT
LEVEL, MENU, level select, save unlock, dusk-timer lose on L2 +
TRY AGAIN, endless wave 1 won + NEXT WAVE, pause/mute in endless,
fails on waves 2/3/4 + run-over + NEW RUN, save/load across reload
(muted 1 -> 1, IndexedDB `/data/.flue_season/flue_season.save`).
See `verify/gpx/results.json` + `verify/gpx/verify-run1.log`.

Sweep run 1 (Dec 16, 2026, final build): **12/12 levels won by
autoplay at EXACT bot score, all 3 stars, all missions met, 0
mistakes, 0 removals, 0 real errors** — L1 2275, L2 2825, L3 3150,
L4 3025, L5 3575, L6 4200, L7 4075, L8 4750, L9 4550, L10 4400,
L11 4300, L12 4200.
See `verify/gpx/sweep_results.json` + `verify/gpx/sweep-run1.log`.

Save probe (Dec 16, 2026): `node verify/gpx/probe_save.js
flue-season "Flue Season" FlueSeason` — **PROBE PASS**: boot
muted=0, M sets muted=1, 20s IDBFS wait, IndexedDB keys
`["/data/.Defold", "/data/.flue_season",
"/data/.flue_season/flue_season.save"]`, reload boot muted=1.
See `verify/gpx/probe-save.log`.

## Assets (all from real GamePix-build gameplay, verify/gpx/)

- Cover 1360x850 (`dist/gpx-upload/cover_1360x850.jpg`, 194,487
  bytes): shot 04 (L1 mid-placement: three orange bricks sealed,
  flue oven open, stone cells, brick tray with a check; mission
  banner expired). Crop (0,40,1024,640) wall + tray below the HUD;
  title low at 0.90 over the dusk strip.
- Icon 256x256 (`dist/gpx-upload/icon_256x256.jpg`, 25,637 bytes):
  same shot, crop (0,20,620,640) mirroring the GD 512x512 crop,
  wall only, title low.
- Built with `~/workspace/defold/projects/tools/make_gpx_assets.py
  flue-season` (scoped run; the flue-season job was appended to the
  tool in this conversion).

## Listing (GamePix dashboard)

- Title: Flue Season (11 chars, no colon; fallback "Flue Season
  Sweep" if taken globally at submission).
- Description: `dist/gpx-upload/description.txt` (355 chars, no
  em-dashes) — reused verbatim from the GD listing copy.
  Instructions: `dist/gpx-upload/instructions.txt` (373 chars) —
  also reused verbatim from GD. Tags: `dist/gpx-upload/tags.txt` —
  puzzle (main), brain, casual, arcade. All from the verified
  GamePix tag vocabulary; the GD tags (logic, thinking, relaxing,
  point-and-click, tiles) do NOT exist on GamePix and were dropped.
- Orientation: Landscape (1136x640). Engine: HTML5-JS. SDK
  integration: checked. Desktop + Mobile friendly: both checked.
- "Allow Distribution": ON.
- REVIEW LOCK: submit only the verified final build.
- Owed preview tests: the real Player sound toggle dispatching into
  the soundOff/soundOn handlers (declared + functional headless;
  the Dec 11 warning should be gone — confirm in the preview), plus
  the normal preview play-test. Headless gaps (standing, all factory
  games): real-browser / real-device input, the live GamePix Player
  ad fill, and audio audition (exercised headless, not heard) are
  not proven by the local SDK simulation.

## Re-enable GameDistribution (GD lane, do NOT do this for GamePix)

1. Copy the contents of
   `~/workspace/defold/projects/flue-season-gd-extension/` back
   into the project as `gamedistribution/` (api/, ext.manifest,
   include/, lib/, manifests/, src/).
2. Restore `game.project`: `[library] include_dirs =
   gamedistribution,audio,tweener,ludobits` +
   `[gamedistribution] game_id = PLACEHOLDER` (no GD portal entry
   exists yet — get the real HEX ID from the portal Upload tab when
   one is created).
3. Restore `main/gd_ads.lua` and the GD listener block in
   `main/game.script` from the GD-era code (the GamePix edit
   replaced the `gd_ads.init` block with the `update()` poll and
   deleted gd_ads.lua; the effective-mute helper can stay — GD
   pause/resume would call `apply_mute()` the same way).
4. Rebuild with the extender reverse proxy + `--build-server
   http://127.0.0.1:8080` (GD extension needs the extender), verbs
   `resolve build bundle`, then re-zip into `dist/gd-upload/`.
5. The GamePix files (`main/gpx.lua`, injector, verify_gpx.js) stay
   in the repo unused by the GD build.
