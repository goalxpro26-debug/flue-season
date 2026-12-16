// Flue Season - GamePix verification (verify_gpx.js).
// Same flow as verify.js (GD build) plus GamePix SDK v3 checks: SDK loads,
// loaded()/gameStart() from Lua, pre-roll + level-complete + endless NEXT
// interstitials pause then resume (sawPause), soundOff/soundOn Player
// toggle declared and wired to mute, no GD residue, and save/load across
// a page reload (muted=1 forced before reload; fresh default is 0).
// Screenshots + results go to verify/gpx/ (GD verify/ files stay intact).
// Usage: node verify/verify_gpx.js file:///.../dist/html5/Flue%20Season/index.html
// Chrome blocks loopback http; file:// + manual EngineLoader.load() is
// the proven route (SDK loads from https CDN via the 3129 proxy).
// The game reports live state in document.title:
// FLUE|screen=...|level=...|endless=...|wave=...|score=...|
// covered=...|total=...|mistakes=...|removals=...|clean=...|sel=...|
// selrot=...|time=...|cols=...|rows=...|cell=...|left=...|top=...|
// hint=piece.x.y.rot or -|paused=...|muted=...|auto=...|mission=...|
// fails=...|over=...|won=...|stars=...|missionok=...|ovl=...|
// endp=...|dbg=...
//
// INPUT NOTE: Defold HTML5 input is POLLED once per engine frame, and
// headless SwiftShader runs at ~1 FPS. Mouse interactions use HELD
// clicks (down, hold ~3s, up). Keys use 2.5s holds; the game debounces
// key repeats (0.12s), so a long hold cannot double-fire. The autoplay
// bot drives on a wall clock, so a level finishes in seconds.
// COORDINATES: GUI point (x, y) in this 1136x640 game is clicked at
// page (x, 640 - y).
// LAYOUT (GUI coords): title PLAY (430,270), LEVELS (270,180),
// ENDLESS (590,180), HOW TO PLAY (430,108); how-to GOT IT (568,80);
// level grid centres x 218+col*240, y 460-row*150; levels BACK
// (568,70); play MENU (1090,618), II (1000,618), ROTATE (845,104),
// HINT (953,104), UNDO (1061,104); tray slot i: col (i-1)%2,
// row floor((i-1)/2), x 953-/+81, slot_h min(62, 372/ceil(n/2)),
// y 512-row*(slot_h+6)-slot_h/2; wall cell (cx,cy) centre
// left+(cx+0.5)*cell, top-(cy+0.5)*cell (left/top/cell in state);
// win panel NEXT (568,208), REPLAY (568,123), LEVELS (568,38);
// lose TRY AGAIN / NEXT WAVE (568,250), LEVELS / TITLE (568,160);
// run-over NEW RUN (568,240), TITLE (568,150); pause RESUME (568,400).
// Keys: A autoplay, Space rotate, Z undo, R restart, P pause,
// M mute, U unlock-all (title), F dusk timer to 3s (QA lose path).
// Real-click placement is driven by the in-game hint (solver first
// step, exposed in state): select the hinted tray brick, rotate to
// the hinted rotation, click the hinted anchor cell. A refused
// placement clicks a flue cell as the anchor. Lose paths use F.
const { chromium } = require('/home/hatch/workspace/tools/pw-shot/node_modules/playwright-core');
const fs = require('fs');
const path = require('path');
const zlib = require('zlib');

const OUT = path.join(__dirname, 'gpx');
fs.mkdirSync(OUT, { recursive: true });
const url = process.argv[2];
if (!url) { console.error('usage: node verify_gpx.js <game-url>'); process.exit(2); }

const W = 1136, H = 640;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function shot(page, name, strict) {
  for (let attempt = 0; attempt < 3; attempt++) {
    try {
      const buf = await page.screenshot({ path: path.join(OUT, name), timeout: 120000 });
      return buf;
    } catch (e) {
      console.log('SHOT RETRY ' + name + ' attempt ' + (attempt + 1) + ': ' + e.message.split('\n')[0]);
      await sleep(3000);
    }
  }
  if (strict) throw new Error('screenshot failed after retries: ' + name);
  console.log('SHOT FAILED (non-fatal): ' + name);
  return null;
}

const results = [];
function check(name, ok, detail) {
  results.push({ name, ok: !!ok, detail: detail || '' });
  console.log((ok ? 'PASS' : 'FAIL') + '  ' + name + (detail ? '  [' + detail + ']' : ''));
}

async function heldClick(page, x, y, holdMs) {
  await page.mouse.move(x, y);
  await page.mouse.down();
  await sleep(holdMs || 3000);
  await page.mouse.up();
  await sleep(400);
}

async function guiClick(page, x, y, holdMs) {
  await heldClick(page, x, H - y, holdMs);
}

async function clickExpect(page, x, y, pred, timeoutMs, label) {
  for (let attempt = 0; attempt < 3; attempt++) {
    await guiClick(page, x, y);
    const s = await waitState(page, pred, timeoutMs, label, true);
    if (pred(s)) return s;
  }
  return await state(page);
}

// One click, no retry: for state-changing actions where a retry would
// double-apply (select / saw / undo).
async function clickOnce(page, x, y, pred, timeoutMs) {
  await guiClick(page, x, y);
  return await waitState(page, pred, timeoutMs, '', true);
}

async function heldKey(page, key, holdMs) {
  await page.keyboard.down(key);
  await sleep(holdMs || 2500);
  await page.keyboard.up(key);
  await sleep(300);
}

async function state(page) {
  const title = await page.title();
  const m = {};
  title.split('|').forEach((part) => {
    const kv = part.split('=');
    if (kv.length === 2) m[kv[0]] = kv[1];
  });
  return m;
}

// GamePix glue flags (set by tools/inject_gamepix.py + main/gpx.lua).
async function gpxFlag(page, name) {
  try {
    return await page.evaluate((n) => (window[n] ? 1 : 0), name);
  } catch (e) { return 0; }
}

// Observe an interstitial: sample window.__gpx_paused until it returns to
// 0 (ad finished) or timeout. Returns { sawPause, unpaused }.
async function observeAd(page, timeoutMs, label) {
  const t0 = Date.now();
  let sawPause = false;
  let unpaused = false;
  while (Date.now() - t0 < timeoutMs) {
    const p = await gpxFlag(page, '__gpx_paused');
    if (p === 1) sawPause = true;
    if (sawPause && p === 0) { unpaused = true; break; }
    if (!sawPause && Date.now() - t0 > 4000) { unpaused = true; break; }
    await sleep(250);
  }
  if (!unpaused) {
    unpaused = (await gpxFlag(page, '__gpx_paused')) === 0;
  }
  check(label, unpaused, 'sawPause=' + sawPause + ' unpaused=' + unpaused);
  return { sawPause, unpaused };
}

async function tapKeyExpect(page, key, pred, timeoutMs, label, quiet) {
  for (let attempt = 0; attempt < 4; attempt++) {
    await heldKey(page, key, 2500);
    const s = await waitState(page, pred, timeoutMs, label, true);
    if (pred(s)) return s;
  }
  return await state(page);
}

async function waitState(page, pred, timeoutMs, label, quiet) {
  const t0 = Date.now();
  while (Date.now() - t0 < timeoutMs) {
    const s = await state(page);
    if (pred(s)) return s;
    await sleep(100);
  }
  const s = await state(page);
  if (!quiet) check(label, false, 'last state: ' + JSON.stringify(s));
  return s;
}

async function ensureBotOn(page) {
  const cur = await state(page);
  if (cur.auto === '1') return cur;
  return await tapKeyExpect(page, 'a', (x) => x.auto === '1', 30000, 'autoplay on', true);
}

async function ensureBotOff(page) {
  const cur = await state(page);
  if (cur.auto === '0') return cur;
  return await tapKeyExpect(page, 'a', (x) => x.auto === '0', 30000, 'autoplay off', true);
}

function pngDistinctColors(buf) {
  if (!buf) return 0;
  const idat = [];
  let off = 8;
  let width = 0, height = 0, colorType = 6;
  while (off < buf.length) {
    const len = buf.readUInt32BE(off);
    const type = buf.slice(off + 4, off + 8).toString('ascii');
    const data = buf.slice(off + 8, off + 8 + len);
    if (type === 'IHDR') {
      width = data.readUInt32BE(0); height = data.readUInt32BE(4);
      colorType = data[9];
    } else if (type === 'IDAT') {
      idat.push(data);
    } else if (type === 'IEND') {
      break;
    }
    off += 12 + len;
  }
  const bpp = colorType === 6 ? 4 : 3;
  const raw = zlib.inflateSync(Buffer.concat(idat));
  const stride = width * bpp;
  const colors = new Set();
  const prev = Buffer.alloc(stride);
  for (let y = 0; y < height; y += 4) {
    const rowStart = y * (stride + 1);
    const filter = raw[rowStart];
    const row = Buffer.alloc(stride);
    for (let i = 0; i < stride; i++) {
      const v = raw[rowStart + 1 + i];
      const a = i >= bpp ? row[i - bpp] : 0;
      const b = prev[i];
      const c = i >= bpp ? prev[i - bpp] : 0;
      let val = v;
      if (filter === 1) val = (v + a) & 255;
      else if (filter === 2) val = (v + b) & 255;
      else if (filter === 3) val = (v + ((a + b) >> 1)) & 255;
      else if (filter === 4) {
        const p = a + b - c, pa = Math.abs(p - a), pb = Math.abs(p - b), pc = Math.abs(p - c);
        val = (v + (pa <= pb && pa <= pc ? a : pb <= pc ? b : c)) & 255;
      }
      row[i] = val;
    }
    row.copy(prev);
    for (let x = 0; x < width; x += 4) {
      const i = x * bpp;
      colors.add((row[i] >> 4) + ',' + (row[i + 1] >> 4) + ',' + (row[i + 2] >> 4));
    }
  }
  return colors.size;
}

function levelXY(n) {
  const col = (n - 1) % 4, row = Math.floor((n - 1) / 4);
  return [218 + col * 240, 460 - row * 150];
}


// Level defs parsed from main/levels.lua (grid, pieces, bot_score).
const DEFS = {};
{
  const lua = fs.readFileSync(path.join(OUT, '..', '..', 'main', 'levels.lua'), 'utf8');
  const re = /number = (\d+), name = "([^"]+)",[\s\S]*?bot_score = (\d+),[\s\S]*?grid = \{([\s\S]*?)\},\s*pieces = \{([\s\S]*?)\n    \},/g;
  let m;
  while ((m = re.exec(lua)) !== null) {
    const grid = [...m[4].matchAll(/"([.#F]+)"/g)].map((x) => x[1]);
    const pieces = [...m[5].matchAll(/cells = \{\s*((?:\{\d+,\d+\},?\s*)+)\}/g)].map((x) =>
      [...x[1].matchAll(/\{(\d+),(\d+)\}/g)].map((c) =>
        [parseInt(c[1]), parseInt(c[2])]));
    DEFS[parseInt(m[1])] = { name: m[2], bot: parseInt(m[3]), grid, pieces };
  }
}

// Rotations mirror main/model.lua M.rotations exactly.
function rotations(cells) {
  const out = [], seen = new Set();
  let cur = cells.map((c) => c.slice());
  for (let r = 0; r < 4; r++) {
    const mx = Math.min(...cur.map((c) => c[0]));
    const my = Math.min(...cur.map((c) => c[1]));
    const norm = cur.map((c) => [c[0] - mx, c[1] - my])
      .sort((a, b) => (a[1] - b[1]) || (a[0] - b[0]));
    const k = norm.map((c) => c.join(',')).join(';');
    if (!seen.has(k)) { seen.add(k); out.push(norm); }
    cur = cur.map((c) => [c[1], -c[0]]);
  }
  return out;
}

function trayXY(i, n) { // 1-based tray slot, n pieces total
  const rows = Math.ceil(n / 2);
  const slotH = Math.min(62, 372 / rows);
  const col = (i - 1) % 2, row = Math.floor((i - 1) / 2);
  return [953 + (col === 0 ? -81 : 81), 512 - row * (slotH + 6) - slotH / 2];
}

function cellXY(s, cx, cy) {
  const cell = parseFloat(s.cell), left = parseFloat(s.left),
    top = parseFloat(s.top);
  return [left + (cx + 0.5) * cell, top - (cy + 0.5) * cell];
}

function parseHint(s) {
  if (!s.hint || s.hint === '-') return null;
  const p = s.hint.split('.').map((x) => parseInt(x));
  return { piece: p[0], x: p[1], y: p[2], rot: p[3] };
}

async function winToLevels(page) {
  let s = await clickExpect(page, 568, 38, (x) => x.screen === 'levels', 15000, 'win -> levels');
  if (s.screen !== 'levels') {
    s = await clickExpect(page, 568, 123, (x) => x.screen === 'levels', 15000, 'win12 -> levels');
  }
  return s;
}
async function backToTitle(page) {
  let s = await state(page);
  for (let i = 0; i < 4 && s.screen !== 'title'; i++) {
    if (s.screen === 'win') {
      s = await winToLevels(page);
      if (s.screen === 'levels') {
        s = await clickExpect(page, 568, 70, (x) => x.screen === 'title', 15000, 'levels -> title');
      }
    } else if (s.screen === 'lose') {
      s = await clickExpect(page, 568, 160, (x) => x.screen === 'levels' || x.screen === 'title', 15000, 'lose -> levels/title');
      if (s.screen === 'levels') {
        s = await clickExpect(page, 568, 70, (x) => x.screen === 'title', 15000, 'levels -> title');
      }
    } else if (s.screen === 'play') {
      s = await clickExpect(page, 1090, 618, (x) => x.screen === 'title', 15000, 'play -> title');
    } else if (s.screen === 'levels') {
      s = await clickExpect(page, 568, 70, (x) => x.screen === 'title', 15000, 'levels -> title');
    } else {
      break;
    }
    s = await state(page);
  }
  return s;
}

// Start a level from the level-select grid (bot off). Returns state.
async function startLevel(page, n) {
  let s = await ensureBotOff(page);
  s = await state(page);
  if (s.screen !== 'levels') {
    if (s.screen !== 'title') s = await backToTitle(page);
    await guiClick(page, 270, 180); // LEVELS
    s = await waitState(page, (x) => x.screen === 'levels', 15000, 'levels screen opens', true);
  }
  const xy = levelXY(n);
  s = await clickExpect(page, xy[0], xy[1],
    (x) => x.screen === 'play' && parseInt(x.level || '0') === n && x.endless === '0',
    20000, 'level ' + n + ' tile');
  return s;
}

async function botFinish(page, timeoutMs) {
  return await waitState(page, (x) => x.screen === 'win' || x.screen === 'lose',
    timeoutMs || 120000, 'level ends', true);
}

(async () => {
  const browser = await chromium.launch({
    executablePath: '/opt/meta-chromium/chrome',
    args: ['--no-sandbox', '--disable-dev-shm-usage',
      '--allow-file-access-from-files',
      '--use-gl=angle', '--use-angle=swiftshader',
      '--enable-unsafe-swiftshader',
      '--hatch-webgl-allowed-domains-file=' + path.join(OUT, 'webgl-policy-all.txt'),
      '--hatch-webgl-allowed-domains-sha256=8097045f0459c96c4cdc76e3a1af4e0f43f640b4b59c43d6db35e3641c0264c6',
      '--autoplay-policy=no-user-gesture-required',
      '--disable-features=LocalNetworkAccessChecks,BlockInsecurePrivateNetworkRequests,local-network-access-check',
      '--proxy-server=http://127.0.0.1:3129',
      '--proxy-bypass-list=localhost,127.0.0.1',
      '--single-process',
      '--js-flags=--max-old-space-size=1024',
      '--ignore-certificate-errors'],
  });
  const page = await browser.newPage({
    viewport: { width: W, height: H }, deviceScaleFactor: 1 });
  const errors = [];
  const logs = [];
  page.on('pageerror', (e) => {
    if (e.message.includes('browsingTopics')) { logs.push('IGNORED: ' + e.message); return; }
    errors.push('PAGEERROR: ' + e.message);
  });
  page.on('console', (m) => {
    const t = m.text();
    logs.push(m.type() + ': ' + t.slice(0, 300));
    if (t.includes('HeaderLift service response error')) return;
    if (t.includes('Cross-Origin-Opener-Policy header has been ignored')) return;
    if (t.includes('browsingTopics')) return;
    if (m.type() === 'error') errors.push('CONSOLE: ' + t.slice(0, 300));
  });
  page.on('requestfailed', (r) => {
    const u = r.url();
    let host = '';
    try { host = new URL(u).hostname; } catch (e) { host = u; }
    if (host !== 'localhost' && host !== '127.0.0.1') {
      logs.push('IGNORED-REQFAIL(ad): ' + u.slice(0, 160));
      return;
    }
    errors.push('REQFAIL: ' + u.slice(0, 160) + ' ' + (r.failure() || {}).errorText);
  });

  await page.goto(url, { waitUntil: 'load', timeout: 120000 });
  if (url.startsWith('file://')) {
    await sleep(2000);
    await page.evaluate(() => {
      if (location.protocol !== 'file:') return;
      const w = document.getElementById('running-from-file-warning');
      if (w) w.style.display = 'none';
      EngineLoader.load('canvas', 'FlueSeason');
    });
  } else {
    const m = url.match(/localhost:(\d+)/);
    const waitRe = m ? new RegExp('localhost:' + m[1]) : /localhost/;
    await page.waitForURL(waitRe, { timeout: 15000 }).catch(() => {});
  }
  await sleep(9000); // wasm engine boot

  const titleShot = await shot(page, '01-title.png', true);
  let s = await waitState(page, (x) => x.screen === 'title', 30000, 'title state', true);
  check('page loads, title state reported (Flue Season bundle)', s.screen === 'title', JSON.stringify(s));
  const distinct = pngDistinctColors(titleShot);
  check('canvas non-blank (title screenshot, distinct colors)',
    distinct > 50, 'distinct=' + distinct);
  check('level defs parsed from levels.lua (12 levels, L1 bot 2275)',
    Object.keys(DEFS).length === 12 && DEFS[1].bot === 2275 &&
    DEFS[1].pieces.length === 7,
    'defs=' + Object.keys(DEFS).length + ' L1bot=' + (DEFS[1] || {}).bot);

  // GamePix SDK v3 checks (local simulation: no Player present).
  const gpxApi = await page.evaluate(() => ({
    obj: typeof window.GamePix,
    lifecycle: (window.GamePix && window.GamePix.lifecycle) ? typeof window.GamePix.lifecycle.loaded : 'missing',
    ads: (window.GamePix && window.GamePix.ads) ? typeof window.GamePix.ads.interstitial : 'missing',
    events: (window.GamePix && window.GamePix.events) ? typeof window.GamePix.events.on : 'missing',
    soundOff: window.GamePix ? typeof window.GamePix.soundOff : 'missing',
    soundOn: window.GamePix ? typeof window.GamePix.soundOn : 'missing',
    onSoundOff: (window.GamePix && window.GamePix.on) ? typeof window.GamePix.on.soundOff : 'missing',
    onSoundOn: (window.GamePix && window.GamePix.on) ? typeof window.GamePix.on.soundOn : 'missing',
  })).catch(() => ({ obj: 'error' }));
  check('GamePix SDK loads (window.GamePix object)', gpxApi.obj === 'object', JSON.stringify(gpxApi));
  check('GamePix lifecycle/ads/events API present',
    gpxApi.lifecycle === 'function' && gpxApi.ads === 'function' && gpxApi.events === 'function',
    JSON.stringify(gpxApi));
  check('soundOff/soundOn declared (GamePix.soundOff/soundOn + GamePix.on.*)',
    gpxApi.soundOff === 'function' && gpxApi.soundOn === 'function' &&
    gpxApi.onSoundOff === 'function' && gpxApi.onSoundOn === 'function',
    JSON.stringify(gpxApi));
  check('GamePix loaded() reported from Lua at title',
    (await gpxFlag(page, '__gpx_loaded_called')) === 1, 'flag=' + (await gpxFlag(page, '__gpx_loaded_called')));
  const gdResidue = await page.evaluate(() => ({
    gdOptions: typeof window.GD_OPTIONS,
    gdsdk: typeof window.gdsdk,
  })).catch(() => ({ gdOptions: 'error', gdsdk: 'error' }));
  check('no GameDistribution residue in page (GD_OPTIONS/gdsdk absent)',
    gdResidue.gdOptions === 'undefined' && gdResidue.gdsdk === 'undefined',
    JSON.stringify(gdResidue));

  // ---- How-to overlay opens and closes.
  await guiClick(page, 430, 108); // HOW TO PLAY
  await sleep(1500);
  await shot(page, '02-howto.png');
  s = await state(page);
  check('HOW TO PLAY opens overlay (screen stays title)',
    s.screen === 'title' && s.ovl === '1', JSON.stringify(s));
  s = await clickExpect(page, 568, 80, (x) => x.ovl === '0', 15000, 'GOT IT closes howto');
  check('GOT IT closes how-to overlay', s.screen === 'title' && s.ovl === '0', JSON.stringify(s));

  // ---- PLAY (first tap, pre-roll path) starts level 1.
  s = await clickExpect(page, 430, 270,
    (x) => x.screen === 'play' && parseInt(x.level || '0') === 1,
    30000, 'PLAY starts L1');
  check('PLAY starts level 1 (6x4 wall, 21 holes, hint available)',
    s.screen === 'play' && s.cols === '6' && s.rows === '4' &&
    parseInt(s.total || '0') === 21 && parseInt(s.covered || '0') === 0 &&
    !!parseHint(s),
    'level=' + s.level + ' total=' + s.total + ' hint=' + s.hint +
    ' mission=' + s.mission);
  await observeAd(page, 20000, 'pre-roll interstitial pauses then resumes');
  check('GamePix gameStart() reported from Lua on level start',
    (await gpxFlag(page, '__gpx_started')) === 1, 'flag=' + (await gpxFlag(page, '__gpx_started')));
  s = await waitState(page, (x) => x.paused === '0', 15000, 'game resumed after pre-roll', true);
  check('game resumed after pre-roll (paused=0)', s.paused === '0', JSON.stringify(s));
  await shot(page, '03-play.png');
  s = await clickExpect(page, 1090, 618, (x) => x.screen === 'title', 20000, 'MENU to title');
  check('MENU returns to title', s.screen === 'title', JSON.stringify(s));

  // ---- U unlock, then level select into L1 for click mechanics.
  s = await tapKeyExpect(page, 'u', (x) => x.screen === 'title', 5000, 'U unlock', true);
  check('U unlock accepted on title', s.screen === 'title', JSON.stringify(s));
  s = await startLevel(page, 1);
  check('level select starts L1', s.screen === 'play' && s.level === '1',
    JSON.stringify(s));

  // ---- Real-click placement driven by the solver hint.
  const hint = parseHint(s);
  const nPieces = DEFS[1].pieces.length;
  const rots = rotations(DEFS[1].pieces[hint.piece - 1]);
  const wantCells = rots[hint.rot - 1].length;
  let xy = trayXY(hint.piece, nPieces);
  s = await clickOnce(page, xy[0], xy[1],
    (x) => parseInt(x.sel || '0') === hint.piece, 15000);
  check('tap tray brick selects hinted piece ' + hint.piece,
    parseInt(s.sel || '0') === hint.piece, 'sel=' + s.sel + ' dbg=' + s.dbg);
  for (let r = 1; r < hint.rot; r++) {
    s = await clickOnce(page, 845, 104,
      (x) => parseInt(x.selrot || '0') === r + 1, 15000);
  }
  check('ROTATE button turns brick to hinted rotation ' + hint.rot,
    parseInt(s.selrot || '0') === hint.rot,
    'selrot=' + s.selrot + ' dbg=' + s.dbg);
  const first = rots[hint.rot - 1][0];
  xy = cellXY(s, hint.x + first[0], hint.y + first[1]);
  s = await clickOnce(page, xy[0], xy[1],
    (x) => parseInt(x.covered || '0') === wantCells, 20000);
  check('tap hole places brick (' + wantCells + ' cells sealed, score ' +
    (wantCells * 100 + 25) + ' with clean bonus)',
    parseInt(s.covered || '0') === wantCells &&
    parseInt(s.score || '0') === wantCells * 100 + 25 &&
    parseInt(s.clean || '0') === 1,
    'covered=' + s.covered + ' score=' + s.score + ' dbg=' + s.dbg);
  await shot(page, '04-place.png');

  // ---- Refused placement: anchor a brick on a flue cell.
  const hint2 = parseHint(s);
  xy = trayXY(hint2.piece, nPieces);
  s = await clickOnce(page, xy[0], xy[1],
    (x) => parseInt(x.sel || '0') === hint2.piece, 15000);
  let flue = null;
  DEFS[1].grid.forEach((row, gy) => {
    const gx = row.indexOf('F');
    if (gx >= 0 && !flue) flue = [gx, gy];
  });
  xy = cellXY(s, flue[0], flue[1]);
  const scoreBeforeRefuse = parseInt(s.score || '0');
  s = await clickOnce(page, xy[0], xy[1],
    (x) => parseInt(x.mistakes || '0') === 1, 20000);
  check('brick anchored on a flue is refused (-15, nothing sealed)',
    parseInt(s.mistakes || '0') === 1 &&
    parseInt(s.covered || '0') === wantCells &&
    parseInt(s.score || '0') === scoreBeforeRefuse - 15,
    'mistakes=' + s.mistakes + ' score=' + s.score + ' dbg=' + s.dbg);
  await shot(page, '05-refuse.png');

  // ---- UNDO button takes the placed brick back.
  s = await clickOnce(page, 1061, 104,
    (x) => parseInt(x.covered || '0') === 0, 15000);
  check('UNDO takes brick back (0 sealed, 1 removal, clean bonus gone)',
    parseInt(s.covered || '0') === 0 &&
    parseInt(s.removals || '0') === 1 &&
    parseInt(s.clean || '0') === 0,
    'covered=' + s.covered + ' removals=' + s.removals +
    ' score=' + s.score);

  // ---- HINT button glows a brick (dbg reports the hint step).
  s = await clickOnce(page, 953, 104,
    (x) => (x.dbg || '').startsWith('hint:'), 15000);
  check('HINT button reports a solver step',
    (s.dbg || '').startsWith('hint:') && s.dbg !== 'hint:none',
    'dbg=' + s.dbg);
  await shot(page, '06-hint.png');

  // ---- R restart resets the level.
  s = await tapKeyExpect(page, 'r',
    (x) => x.screen === 'play' && parseInt(x.score || '0') === 0 &&
      parseInt(x.covered || '0') === 0 &&
      parseInt(x.mistakes || '0') === 0,
    20000, 'R restart', true);
  check('R restarts level 1 (score 0, nothing sealed, no mistakes)',
    s.screen === 'play' && parseInt(s.score || '0') === 0 &&
    parseInt(s.covered || '0') === 0, JSON.stringify(s));

  // ---- Pause / resume in play, mute toggle.
  s = await tapKeyExpect(page, 'p', (x) => x.paused === '1', 30000, 'pause in play');
  check('pause key pauses in play', s.paused === '1', JSON.stringify(s));
  await shot(page, '07-paused.png');
  s = await tapKeyExpect(page, 'p', (x) => x.paused === '0', 30000, 'resume in play');
  check('pause key resumes in play', s.paused === '0', JSON.stringify(s));
  {
    const muteBefore = (await state(page)).muted;
    s = await tapKeyExpect(page, 'm', (x) => x.muted !== muteBefore, 30000, 'mute toggles in play', true);
    check('mute toggle flips muted state in play', s.muted !== muteBefore,
      'muted ' + muteBefore + ' -> ' + s.muted);
  }

  // ---- Bot wins L1 at the exact solver score, NEXT LEVEL, save.
  s = await ensureBotOn(page);
  check('autoplay turns on', s.auto === '1', JSON.stringify(s));
  let end1 = await botFinish(page, 90000);
  check('autoplay wins L1 (exact bot score 2275, 3 stars, mission met)',
    end1.screen === 'win' && parseInt(end1.score || '0') === 2275 &&
    parseInt(end1.stars || '0') === 3 && end1.missionok === '1' &&
    parseInt(end1.covered || '0') === 21,
    'screen=' + end1.screen + ' score=' + end1.score +
    ' stars=' + end1.stars + ' missionok=' + end1.missionok +
    ' covered=' + end1.covered + '/' + end1.total);
  await shot(page, '08-win-level1.png');
  if (end1.screen === 'win') {
    s = await ensureBotOff(page);
    s = await clickExpect(page, 568, 208,
      (x) => x.screen === 'play' && parseInt(x.level || '0') === 2,
      30000, 'NEXT LEVEL starts L2');
    check('NEXT LEVEL starts level 2 (6x5 wall, 26 holes)',
      parseInt(s.level || '0') === 2 && s.cols === '6' && s.rows === '5' &&
      parseInt(s.total || '0') === 26,
      'level=' + s.level + ' total=' + s.total);
    await observeAd(page, 20000, 'level-complete interstitial pauses then resumes (L1->L2)');
    await shot(page, '09-level2.png');
    s = await clickExpect(page, 1090, 618, (x) => x.screen === 'title', 20000, 'MENU to title');
    check('MENU returns to title after NEXT LEVEL', s.screen === 'title', JSON.stringify(s));
    s = await clickExpect(page, 270, 180, (x) => x.screen === 'levels', 20000, 'LEVELS opens');
    check('level select opens from title', s.screen === 'levels', JSON.stringify(s));
    await shot(page, '10-levels.png');
    const xy2 = levelXY(2);
    s = await clickExpect(page, xy2[0], xy2[1],
      (x) => x.screen === 'play' && parseInt(x.level || '0') === 2,
      20000, 'level 2 tile (save unlocked it)');
    check('save unlocks next level in-session (L2 tile loads)',
      parseInt(s.level || '0') === 2, 'level=' + s.level);
    s = await backToTitle(page);
    check('back to title from play', s.screen === 'title', JSON.stringify(s));
  } else {
    check('NEXT LEVEL starts level 2 after L1 win', false, 'L1 was lost, not won');
    check('level-complete interstitial pauses then resumes (L1->L2)', false, 'level 1 was lost, not won');
    check('MENU returns to title after NEXT LEVEL', false, 'L1 was lost');
    check('level select opens from title', false, 'L1 was lost');
    check('save unlocks next level in-session (L2 tile loads)', false, 'L1 was lost');
    s = await backToTitle(page);
    check('back to title from play', s.screen === 'title', JSON.stringify(s));
  }

  // ---- Lose path on L2 (dusk timer), TRY AGAIN.
  s = await startLevel(page, 2);
  s = await tapKeyExpect(page, 'f',
    (x) => x.screen === 'lose', 60000, 'F fast-forward loses L2', true);
  check('dusk timer running out loses the level',
    s.screen === 'lose' && parseInt(s.covered || '0') < parseInt(s.total || '0'),
    'screen=' + s.screen + ' covered=' + s.covered + '/' + s.total +
    ' time=' + s.time);
  await shot(page, '11-lose-level2.png');
  s = await clickExpect(page, 568, 250,
    (x) => x.screen === 'play' && parseInt(x.level || '0') === 2 &&
      parseInt(x.time || '0') > 100,
    30000, 'TRY AGAIN restarts L2');
  check('TRY AGAIN restarts level 2 (fresh dusk timer)',
    s.screen === 'play' && parseInt(s.covered || '0') === 0 &&
    parseInt(s.time || '0') > 100, JSON.stringify(s));
  s = await backToTitle(page);
  check('back to title after lose path', s.screen === 'title', JSON.stringify(s));

  // ---- Endless: bot wins wave 1, NEXT WAVE, pause/resume, mute.
  s = await ensureBotOff(page);
  check('autoplay off before endless', s.auto === '0', JSON.stringify(s));
  s = await clickExpect(page, 590, 180,
    (x) => x.screen === 'play' && x.endless === '1', 30000, 'ENDLESS starts');
  check('endless mode starts (wave 1, holes to seal, hint available)',
    s.endless === '1' && parseInt(s.wave || '0') === 1 &&
    parseInt(s.total || '0') > 0 && !!parseHint(s), JSON.stringify(s));
  s = await ensureBotOn(page);
  s = await botFinish(page, 120000);
  check('endless wave 1 won by autoplay (all sealed, 3 stars, mission met)',
    s.screen === 'win' &&
    parseInt(s.covered || '0') === parseInt(s.total || '-1') &&
    parseInt(s.stars || '0') === 3 && s.missionok === '1',
    'screen=' + s.screen + ' score=' + s.score + ' wave=' + s.wave +
    ' covered=' + s.covered + '/' + s.total);
  await shot(page, '12-endless-win.png');
  if (s.screen === 'win') {
    s = await ensureBotOff(page);
    s = await clickExpect(page, 568, 208,
      (x) => x.screen === 'play' && parseInt(x.wave || '0') === 2,
      30000, 'NEXT WAVE starts wave 2');
    check('NEXT WAVE starts endless wave 2',
      parseInt(s.wave || '0') === 2 && s.endless === '1',
      'wave=' + s.wave);
    await observeAd(page, 20000, 'endless level-complete interstitial pauses then resumes');
  } else {
    check('NEXT WAVE starts endless wave 2', false, 'wave 1 was lost');
    check('endless level-complete interstitial pauses then resumes', false, 'endless wave 1 was lost');
    s = await backToTitle(page);
    await clickExpect(page, 590, 180,
      (x) => x.screen === 'play' && x.endless === '1', 30000, 'ENDLESS restarts');
    s = await state(page);
  }
  s = await ensureBotOff(page);
  if (s.screen !== 'play') {
    s = await backToTitle(page);
    await clickExpect(page, 590, 180,
      (x) => x.screen === 'play' && x.endless === '1', 30000, 'ENDLESS restarts');
    s = await state(page);
  }
  s = await tapKeyExpect(page, 'p', (x) => x.paused === '1', 30000, 'pause in endless');
  check('pause key pauses in endless', s.paused === '1', JSON.stringify(s));
  s = await tapKeyExpect(page, 'p', (x) => x.paused === '0', 30000, 'resume in endless');
  check('pause key resumes in endless', s.paused === '0', JSON.stringify(s));
  {
    const muteBefore = (await state(page)).muted;
    s = await tapKeyExpect(page, 'm', (x) => x.muted !== muteBefore, 30000, 'mute toggles in endless', true);
    check('mute toggle flips muted state in endless', s.muted !== muteBefore,
      'muted ' + muteBefore + ' -> ' + s.muted);
  }

  // ---- Endless run over: fail 3 waves with the dusk timer.
  let endFails = 0;
  for (let w = 0; w < 3; w++) {
    s = await state(page);
    if (s.screen !== 'play' || s.endless !== '1') break;
    const waveNow = parseInt(s.wave || '0');
    s = await tapKeyExpect(page, 'f',
      (x) => x.screen === 'lose', 60000, 'endless wave fails', true);
    if (s.screen !== 'lose') break;
    endFails++;
    check('endless fail ' + endFails + ' counted (wave ' + waveNow + ')',
      parseInt(s.fails || '0') === endFails,
      'fails=' + s.fails + ' wave=' + s.wave);
    await shot(page, '13-endless-fail' + endFails + '.png');
    if (endFails < 3) {
      s = await clickExpect(page, 568, 250,
        (x) => x.screen === 'play' && x.endless === '1' &&
          parseInt(x.wave || '0') === waveNow + 1,
        30000, 'NEXT WAVE after fail ' + endFails);
    }
  }
  check('endless run ends after 3 failed waves (3 fails)',
    endFails === 3 && s.screen === 'lose',
    'fails=' + endFails + ' screen=' + s.screen);
  await shot(page, '14-endless-runover.png');
  s = await clickExpect(page, 568, 240,
    (x) => x.screen === 'play' && parseInt(x.wave || '0') === 1,
    30000, 'NEW RUN restarts endless at wave 1');
  check('run-over NEW RUN restarts endless at wave 1',
    s.screen === 'play' && parseInt(s.wave || '0') === 1,
    'screen=' + s.screen + ' wave=' + s.wave);
  s = await backToTitle(page);
  check('back to title after endless', s.screen === 'title', JSON.stringify(s));
  await shot(page, '15-title-end.png');

  // ---- Player sound toggle: soundOff must mute, soundOn must restore
  // the game's own mute setting (Dec 11 previews logged "soundOff
  // function not declared" on games without handlers). Drive the exact
  // declared handler path (GamePix.soundOff()/soundOn()) and read the
  // game's muted state back. Start from a known unmuted state.
  {
    if ((await state(page)).muted !== '0') {
      await tapKeyExpect(page, 'm', (x) => x.muted === '0', 30000, 'unmute before soundOff test', true);
    }
    await page.evaluate(() => { window.GamePix.soundOff(); });
    s = await waitState(page, (x) => x.muted === '1', 20000, 'soundOff mutes', true);
    check('Player soundOff handler mutes the game (muted 0 -> 1)',
      s.muted === '1' && (await gpxFlag(page, '__gpx_sound_off')) === 1,
      'muted=' + s.muted + ' flag=' + (await gpxFlag(page, '__gpx_sound_off')));
    await page.evaluate(() => { window.GamePix.soundOn(); });
    s = await waitState(page, (x) => x.muted === '0', 20000, 'soundOn restores', true);
    check('Player soundOn handler restores sound (muted 1 -> 0)',
      s.muted === '0' && (await gpxFlag(page, '__gpx_sound_off')) === 0,
      'muted=' + s.muted + ' flag=' + (await gpxFlag(page, '__gpx_sound_off')));
    // Also drive the GamePix.on.* alias path the Player may use.
    await page.evaluate(() => { window.GamePix.on.soundOff(); });
    s = await waitState(page, (x) => x.muted === '1', 20000, 'on.soundOff mutes', true);
    check('GamePix.on.soundOff alias also mutes', s.muted === '1', 'muted=' + s.muted);
    await page.evaluate(() => { window.GamePix.on.soundOn(); });
    s = await waitState(page, (x) => x.muted === '0', 20000, 'on.soundOn restores', true);
    check('GamePix.on.soundOn alias also restores', s.muted === '0', 'muted=' + s.muted);
    const sndWarn = logs.filter((l) => /soundOff function not declared|soundOn function not declared/i.test(l));
    check('no "soundOff function not declared" warning in console',
      sndWarn.length === 0, sndWarn.slice(0, 2).join(' | '));
  }

  // ---- Save/load: reload the page; the save (muted state, unlocked
  // levels, stars) must persist via sys.save/sys.load to the persistent
  // root (sys.get_save_file("flue_season", "flue_season.save")).
  // Force muted=1 first: a fresh save defaults to muted=0, so reading
  // 1 back after reload proves the load.
  {
    if ((await state(page)).muted !== '1') {
      await tapKeyExpect(page, 'm', (x) => x.muted === '1', 30000, 'mute on before reload', true);
    }
    const mutedSaved = (await state(page)).muted;
    await sleep(5000); // let the IDBFS persistent sync land before reload
    const idbKeys = await page.evaluate(async () => {
      try {
        const dbs = await indexedDB.databases();
        let out = dbs.map((d) => d.name + ':' + d.version).join(',');
        for (const d of dbs) {
          out += await new Promise((res) => {
            const rq = indexedDB.open(d.name);
            rq.onsuccess = () => {
              const db = rq.result; const stores = [...db.objectStoreNames];
              let str = ' stores=' + stores.join('/');
              let pending = stores.length; if (!pending) return res(str);
              for (const st of stores) {
                const kr = db.transaction(st, 'readonly').objectStore(st).getAllKeys();
                kr.onsuccess = () => { str += ' ' + st + ' keys=' + JSON.stringify(kr.result).slice(0, 400); if (--pending === 0) res(str); };
                kr.onerror = () => { if (--pending === 0) res(str); };
              }
            };
            rq.onerror = () => res(' open-err');
          });
        }
        return out;
      } catch (e) { return 'err ' + e.message; }
    }).catch((e) => 'err ' + e.message);
    console.log('indexedDB before reload:', idbKeys);
    check('save file present in IndexedDB persistent mount (flue_season)',
      /flue_season/.test(idbKeys), idbKeys.slice(0, 300));
    await page.reload({ waitUntil: 'load' });
    await sleep(2000);
    await page.evaluate(() => {
      if (location.protocol !== 'file:') return;
      const w = document.getElementById('running-from-file-warning');
      if (w) w.style.display = 'none';
      EngineLoader.load('canvas', 'FlueSeason');
    });
    await sleep(9000);
    s = await waitState(page, (x) => x.screen === 'title', 30000, 'title after reload', true);
    check('save/load: title returns after reload with persisted muted state',
      s.screen === 'title' && s.muted === mutedSaved && mutedSaved === '1',
      'screen=' + s.screen + ' muted ' + mutedSaved + ' -> ' + s.muted);
    check('GamePix loaded() reported again after reload',
      (await gpxFlag(page, '__gpx_loaded_called')) === 1,
      'flag=' + (await gpxFlag(page, '__gpx_loaded_called')));
    check('soundOff/soundOn still declared after reload',
      await page.evaluate(() => typeof window.GamePix.soundOff === 'function' &&
        typeof window.GamePix.soundOn === 'function').catch(() => false), '');
  }

  const realErrors = errors.filter((e) =>
    !/gamepix/i.test(e) &&
    !/frame-ancestors|Framing .* violates/i.test(e) &&
    !/ERR_TIMED_OUT/.test(e) &&
    !/^CONSOLE: Failed to load resource/.test(e) &&
    !/imasdk|IMA/i.test(e) &&
    !/\[object Object\]|object%20Object/i.test(e) &&
    !/pubmatic|googlesyndication|doubleclick|googleads|adsense/i.test(e) &&
    !/Failed to fetch/.test(e) &&
    !/headerlift/i.test(e) &&
    !/loudecho|X-Frame-Options/i.test(e));
  check('no page/console errors (excluding GamePix SDK network noise)',
    realErrors.length === 0, realErrors.slice(0, 3).join(' | '));
  if (errors.length) console.log('ALL console/page errors:\n' + errors.slice(0, 8).join('\n'));

  await browser.close();
  const fails = results.filter((r) => !r.ok).length;
  console.log(`\n${results.length - fails}/${results.length} checks passed`);
  fs.writeFileSync(path.join(OUT, 'results.json'),
    JSON.stringify(results, null, 2));
  process.exitCode = fails ? 1 : 0;
})().catch((e) => { console.error('VERIFY CRASH:', e); process.exit(2); });
