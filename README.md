# Flue Season

Rebuild the bread-oven wall before dusk. Seal every hole with the
clay bricks in your tray to keep the heat in for the bake, but
never seal a flue: the smoke needs its way out. Rotate chunky
brick shapes around the solid stone already in the wall, take
bricks back when a shape will not fit, and finish before the sun
timer runs out. Seal the heat in, let the smoke out.

Category: Casual (DIY). Slug: flue-season. Defold 1.14.0, HTML5
(wasm-web), 1136x640, stretch scaling. GameDistribution SDK
vendored in gamedistribution/ with game_id PLACEHOLDER (pre-roll
on first Play tap, interstitial on Next after a level,
SDK_GAME_PAUSE pauses and mutes, ad errors resume).

Game 27 of the factory, second DIY game (owner direction Dec 11,
2026). Antialgorithm: idea seed dig / two rules that fight / one
person / running out of space / school gym / Faroe Islands /
smoke; visual seed stack / playground at dusk / Philippines /
colors of a place at a set hour. Default DIY pick rejected: a
fix-it workshop where customers order repairs and you pick the
right tool. Move: a bread-oven wall where two rules fight over
the same grid, seal every hole for heat except the flue holes
that must stay open for smoke, because the seed constraint is
two rules that fight and the anchor is smoke. Name is not the
two most obvious words (no Oven Builder, no Brick Wall).

Built with three pure-Lua addons from the installed library in
~/workspace/defold/extensions/: tweener (insality) for placement
pop and refuse shake, audio (insality) for grouped music/SFX
with fades and random pitch, and ludobits (britzl) util for
layout math. All art is drawn in code with PIL
(tools/make_art.py), all audio is synthesized with numpy
(tools/synth_audio.py), and levels are generated and
solver-verified by tools/gen_levels.py (exact tiling by
construction, backtracking solver re-check; the in-game autoplay
bot plays a solver solution and lands on the exact bot score
every level).

## How to play

- Tap a brick in the tray, tap ROTATE to turn it, then tap a
  hole. The tapped hole becomes the brick's top cell.
- Round flue holes must stay open. Solid stone cannot be
  covered. A refused placement costs 15 points.
- Tap a placed brick to take it back, or UNDO the last one.
  Clean bricks never taken back earn +25. HINT glows a brick
  and where it can go.
- Seal every hole before the dusk timer ends to win.
- Space rotates, Z undoes, P pauses, M mutes, R restarts.
- 12 levels with rotating missions (take-backs, refused
  placements, clean bricks, light left, score), stars, saved
  progress, level select, and endless dusk waves (3 failed
  walls end the run).

## Build

    export JAVA_TOOL_OPTIONS="-Djava.net.preferIPv4Stack=true -Djavax.net.ssl.trustStore=$HOME/workspace/tools/egress-truststore.jks -Djavax.net.ssl.trustStorePassword=changeit -Dhttp.proxyHost=127.0.0.1 -Dhttp.proxyPort=3129 -Dhttps.proxyHost=127.0.0.1 -Dhttps.proxyPort=3129 -Dhttp.nonProxyHosts=localhost|127.0.0.1"
    ~/workspace/defold/run-bob.sh --build-server http://127.0.0.1:8080 --platform wasm-web --variant release --archive --bundle-output dist/html5 resolve build bundle

Proxies must be running first (3129 forwarder, 8080 extender
reverse proxy); see docs/gamedistribution.md.

## Verify

Serve the bundle and run the headless battery plus the 12-level
autoplay sweep (exact bot scores, 3 stars, missions met):

    cd "dist/html5/Flue Season" && python3 -m http.server 8909
    node verify/verify.js "file://$PWD/verify/redirect.html"
    node verify/sweep_levels.js

## Pack

    node verify/shot_midgame.js
    python3 tools/make_thumbnails.py
    python3 tools/pack_gd_upload.py

Pack lands in dist/gd-upload/ (zip with index.html at root, 5 JPG
thumbnails from real gameplay, listing copy, activation notes).
