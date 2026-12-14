// Flue Season - capture a real mid-game screenshot for thumbnails.
// Unlocks all levels, starts level 8, lets the autoplay bot seal
// about 60% of the wall, stops the bot, saves verify/midgame.png.
// Usage: node verify/shot_midgame.js (server on 8909 must be running)
const { chromium } = require('/home/hatch/workspace/tools/pw-shot/node_modules/playwright-core');
const fs = require('fs');
const path = require('path');

const OUT = __dirname;
const W = 1136, H = 640;
const url = 'file:///home/hatch/workspace/defold/projects/flue-season/verify/redirect.html';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function heldClick(page, x, y, holdMs) {
  await page.mouse.move(x, y);
  await page.mouse.down();
  await sleep(holdMs || 3000);
  await page.mouse.up();
  await sleep(400);
}
async function guiClick(page, x, y) { await heldClick(page, x, H - y); }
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
  await page.goto(url, { waitUntil: 'load', timeout: 120000 });
  await sleep(9000);
  let s = await waitState(page, (x) => x.screen === 'title', 30000);
  console.log('title:', JSON.stringify(s));
  await tapKeyExpect(page, 'u', (x) => x.screen === 'title', 5000);
  s = await clickExpect(page, 270, 180, (x) => x.screen === 'levels', 20000);
  // Level 8 tile: col 3, row 1.
  s = await clickExpect(page, 218 + 3 * 240, 460 - 150,
    (x) => x.screen === 'play' && x.level === '8', 20000);
  console.log('L8:', JSON.stringify(s));
  s = await tapKeyExpect(page, 'a', (x) => x.auto === '1', 30000);
  s = await waitState(page, (x) =>
    parseInt(x.covered || '0') >= Math.floor(parseInt(x.total || '1') * 0.6),
    120000);
  console.log('midgame:', s.covered + '/' + s.total);
  s = await tapKeyExpect(page, 'a', (x) => x.auto === '0', 30000);
  await sleep(2500); // let the mission banner and popups clear
  await page.screenshot({ path: path.join(OUT, 'midgame.png'), timeout: 120000 });
  console.log('wrote verify/midgame.png, state:', JSON.stringify(await state(page)));
  await browser.close();
})().catch((e) => { console.error('SHOT CRASH:', e); process.exit(2); });
