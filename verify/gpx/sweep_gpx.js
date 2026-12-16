// Flue Season - full 12-level autoplay sweep, GamePix build (owner full-gameplay-test rule).
// U-unlocks all levels on the title screen, turns the autoplay bot on, then
// wins every level 1..12 in turn via the level-select grid, recording the
// result of each. Writes verify/gpx/sweep_results.json.
// Expected bot scores come from main/levels.lua (bot_score per level,
// produced by tools/gen_levels.py; every level is an exact tiling and
// the in-game bot plays a backtracking solver solution with no
// mistakes or take-backs, so the real game must land EXACTLY on
// bot_score with 3 stars and the mission met on every level. The
// dusk timer is generous against the bot's 0.22s steps.
// Usage: node verify/gpx/sweep_gpx.js (file:// GamePix bundle, manual EngineLoader.load)
const { chromium } = require('/home/hatch/workspace/tools/pw-shot/node_modules/playwright-core');
const fs = require('fs');
const path = require('path');

const OUT = __dirname; // verify/gpx/
const W = 1136, H = 640;
const url = 'file:///home/hatch/workspace/defold/projects/flue-season/dist/html5/Flue%20Season/index.html';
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
function log(...a) { console.log(...a); }

// Expected bot scores, parsed from main/levels.lua (bot_score = N).
const EXPECTED = {};
{
  const lua = fs.readFileSync(path.join(OUT, '..', '..', 'main', 'levels.lua'), 'utf8');
  const re = /number = (\d+), name = \"[^\"]+\",[\s\S]*?bot_score = (\d+),/g;
  let m;
  while ((m = re.exec(lua)) !== null) EXPECTED[parseInt(m[1])] = parseInt(m[2]);
}
log('expected bot scores:', JSON.stringify(EXPECTED));

async function heldClick(page, x, y, holdMs) {
  await page.mouse.move(x, y);
  await page.mouse.down();
  await sleep(holdMs || 3000);
  await page.mouse.up();
  await sleep(400);
}
async function guiClick(page, x, y, holdMs) { await heldClick(page, x, H - y, holdMs); }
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

async function waitState(page, pred, timeoutMs) {
  const t0 = Date.now();
  while (Date.now() - t0 < timeoutMs) {
    const s = await state(page);
    if (pred(s)) return s;
    await sleep(100);
  }
  return await state(page);
}

async function clickExpect(page, x, y, pred, timeoutMs) {
  for (let attempt = 0; attempt < 3; attempt++) {
    await guiClick(page, x, y);
    const s = await waitState(page, pred, timeoutMs);
    if (pred(s)) return s;
  }
  return await state(page);
}

async function tapKeyExpect(page, key, pred, timeoutMs) {
  for (let attempt = 0; attempt < 4; attempt++) {
    await heldKey(page, key, 2500);
    const s = await waitState(page, pred, timeoutMs);
    if (pred(s)) return s;
  }
  return await state(page);
}

function levelXY(n) {
  const col = (n - 1) % 4, row = Math.floor((n - 1) / 4);
  return [218 + col * 240, 460 - row * 150];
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
  page.on('pageerror', (e) => {
    if (e.message.includes('browsingTopics')) return;
    errors.push('PAGEERROR: ' + e.message);
  });
  page.on('console', (m) => {
    const t = m.text();
    if (t.includes('HeaderLift service response error')) return;
    if (t.includes('Cross-Origin-Opener-Policy header has been ignored')) return;
    if (t.includes('browsingTopics')) return;
    if (m.type() === 'error') errors.push('CONSOLE: ' + t.slice(0, 300));
  });

  await page.goto(url, { waitUntil: 'load', timeout: 120000 });
  await sleep(2000);
  await page.evaluate(() => {
    if (location.protocol !== 'file:') return;
    const w = document.getElementById('running-from-file-warning');
    if (w) w.style.display = 'none';
    EngineLoader.load('canvas', 'FlueSeason');
  });
  await sleep(9000); // wasm engine boot
  let s = await waitState(page, (x) => x.screen === 'title', 30000);
  log('title:', JSON.stringify(s));
  await tapKeyExpect(page, 'u', (x) => x.screen === 'title', 5000);
  s = await clickExpect(page, 270, 180, (x) => x.screen === 'levels', 20000);
  log('levels:', s.screen);

  for (let n = 1; n <= 12; n++) {
    const xy = levelXY(n);
    s = await clickExpect(page, xy[0], xy[1],
      (x) => x.screen === 'play' && parseInt(x.level || '0') === n && x.endless === '0',
      20000);
    if (s.screen !== 'play' || parseInt(s.level || '0') !== n) {
      results.push({ level: n, ok: false, detail: 'did not start: ' + JSON.stringify(s) });
      log('L' + n + ' FAIL did not start', JSON.stringify(s));
      break;
    }
    if (s.auto !== '1') {
      s = await tapKeyExpect(page, 'a', (x) => x.auto === '1', 30000);
    }
    s = await waitState(page,
      (x) => x.screen === 'win' || x.screen === 'lose', 180000);
    const score = parseInt(s.score || '0');
    const ok = s.screen === 'win' && score === EXPECTED[n] &&
      parseInt(s.stars || '0') === 3 && s.missionok === '1' &&
      parseInt(s.covered || '0') === parseInt(s.total || '-1') &&
      parseInt(s.mistakes || '0') === 0 &&
      parseInt(s.removals || '0') === 0;
    results.push({
      level: n, ok, screen: s.screen, score, expected: EXPECTED[n],
      stars: s.stars, missionok: s.missionok, mistakes: s.mistakes,
      removals: s.removals, clean: s.clean,
      covered: s.covered + '/' + s.total, time_left: s.time,
    });
    log('L' + n + (ok ? ' PASS' : ' FAIL') + ' screen=' + s.screen +
      ' score=' + score + ' expected=' + EXPECTED[n] +
      ' stars=' + s.stars + ' missionok=' + s.missionok +
      ' covered=' + s.covered + '/' + s.total +
      ' mistakes=' + s.mistakes + ' removals=' + s.removals +
      ' time_left=' + s.time);
    await shot(page, 'sweep-L' + n + '-win.png');
    // Bot off, back to level grid for the next level.
    if (s.auto === '1') {
      await tapKeyExpect(page, 'a', (x) => x.auto === '0', 30000);
    }
    s = await clickExpect(page, 568, 38, (x) => x.screen === 'levels', 15000);
    if (s.screen !== 'levels') {
      s = await clickExpect(page, 568, 123, (x) => x.screen === 'levels', 15000);
    }
    if (s.screen !== 'levels') {
      log('L' + n + ' could not return to levels:', JSON.stringify(s));
      break;
    }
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
  log('real errors:', realErrors.length, realErrors.slice(0, 3).join(' | '));
  const passed = results.filter((r) => r.ok).length;
  log(`\nSWEEP ${passed}/12 levels won by autoplay at exact bot score`);
  fs.writeFileSync(path.join(OUT, 'sweep_results.json'),
    JSON.stringify({ results, realErrors }, null, 2));
  await browser.close();
  process.exitCode = (passed === 12 && realErrors.length === 0) ? 0 : 1;
})().catch((e) => { console.error('SWEEP CRASH:', e); process.exit(2); });
