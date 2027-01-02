// The building finder (1.2 GB) downloads only after the user agrees, and a browser that has it cached is never asked.
//  fresh browser: adding the first example opens the question; no request for its files before the click; "Not now" leaves the quick
//    scan and search working and the detailed scan waiting with a download button; the click starts the download.
//  cached browser (a copy of cache/handcrop_profile, served on the port that filled it): no question, and the detailed scan loads
//    the building finder without one request for its files.
// Screenshots of each state at 1280 px and 390 px go to results/v2/film/consent-*.png.
//   node consent.mjs        (PROFILE=<copy of a profile whose origin 127.0.0.1:61365 holds the models>)
import fs from 'node:fs';
import path from 'node:path';
import { chromium } from '@playwright/test';
import { startServer } from './serve.mjs';
import { launch } from './launch.mjs';

const FILM = 'results/v2/film', EX = JSON.parse(fs.readFileSync('results/v2/pass2_ref.json', 'utf8')).examples, FOLDER = 'data/v2/folders/pass2-small';
const SAM = /huggingface\.co\/.*\/sam3\//;   // the building finder's files on Hugging Face
let ok = true;
const check = (cond, what) => { console.log(`${cond ? 'ok  ' : 'FAIL'} ${what}`); if (!cond) ok = false; };
const shots = async (page, name, at) => {   // at: the part to scroll into view at both widths
  if (at) await page.getByTestId(at).scrollIntoViewIfNeeded();
  await page.screenshot({ path: `${FILM}/consent-${name}-desktop.png` });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.waitForTimeout(300);
  if (at) await page.getByTestId(at).evaluate(e => e.scrollIntoView({ block: 'center' }));
  await page.screenshot({ path: `${FILM}/consent-${name}-narrow.png` });
  await page.setViewportSize({ width: 1280, height: 900 });
};
const watch = page => { const reqs = []; page.on('request', r => reqs.push(r.url())); const errors = []; page.on('pageerror', e => errors.push(e.message)); return { reqs, errors }; };
const ready = page => page.waitForFunction(() => document.getElementById('loading').dataset.state === 'ready', null, { timeout: 300000 });
const scanFolder = async page => {
  await page.evaluate(() => { window.__lastScan = null; });
  await page.setInputFiles('[data-testid=folder-input]', path.resolve(FOLDER));
  await page.waitForFunction(() => window.__lastScan, null, { timeout: 300000 });
};

// ---- fresh browser ----
{
  const srv = await startServer();
  const browser = await launch();
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: 2 });
  const page = await ctx.newPage();
  const { reqs, errors } = watch(page);
  await page.goto(`http://127.0.0.1:${srv.port}/buildings/app.html`);
  await ready(page);
  check(!(await page.getByTestId('consent').isVisible()), 'no question before any example or folder');
  await page.setInputFiles('[data-testid=example-input]', EX.slice(0, 2).map(p => path.resolve(p)));
  await page.getByTestId('consent').waitFor({ state: 'visible', timeout: 10000 });
  await page.getByTestId('example').nth(1).waitFor({ timeout: 60000 });
  await page.waitForTimeout(3000);
  check(true, 'the question opens on the first example');
  check(!reqs.some(u => SAM.test(u)), 'no request for the building finder while it asks');
  await shots(page, 'ask');
  await page.getByTestId('consent-later').click();
  check(await page.getByTestId('finder-download').waitFor({ timeout: 5000 }).then(() => true, () => false), '"Not now": the page offers the download in a banner');
  await shots(page, 'declined');
  await scanFolder(page);
  await page.getByTestId('result').first().waitFor({ timeout: 30000 });
  const results = await page.getByTestId('result').count();
  check(results > 0, `the quick scan and search work without it (${results} results shown)`);
  await page.waitForFunction(() => document.getElementById('pass2Note').textContent.includes('Waiting for the building finder download'), null, { timeout: 30000 })
    .then(() => check(true, 'the detailed scan says it waits for the download'), () => check(false, 'the detailed scan says it waits for the download'));
  check(await page.getByTestId('scan2-download').isVisible() && !(await page.getByTestId('finder-status').isVisible()), 'the button is in the detailed scan row, the banner is gone');
  check(!(await page.getByTestId('consent').isVisible()), 'it is asked only once a visit');
  await page.waitForTimeout(3000);
  check(!reqs.some(u => SAM.test(u)), 'still no request for the building finder after declining');
  await shots(page, 'declined-folder', 'scan2');
  await page.getByTestId('scan2-download').click();
  await page.waitForFunction(() => /Loading the building finder\. [1-9]/.test(document.getElementById('pass2Note').textContent), null, { timeout: 120000 });
  check(reqs.some(u => SAM.test(u)), 'the click starts the download');
  check(!(await page.getByTestId('scan2-download').isVisible()), 'the button goes away once the download starts');
  await shots(page, 'downloading', 'scan2');
  check(!errors.length, `no page errors ${errors.join(' | ')}`);
  await ctx.close(); await browser.close(); srv.close();
}

// ---- cached browser ----
{
  const PROFILE = process.env.PROFILE;
  if (!PROFILE) throw new Error('set PROFILE to a copy of cache/handcrop_profile');
  const srv = await startServer(61365);
  const ctx = await chromium.launchPersistentContext(PROFILE, { headless: false, viewport: { width: 1280, height: 900 }, deviceScaleFactor: 2,
    args: ['--enable-unsafe-webgpu', '--enable-features=Vulkan,WebGPU', '--use-angle=metal'] });
  const page = ctx.pages()[0] || await ctx.newPage();
  const { reqs, errors } = watch(page);
  await page.goto('http://127.0.0.1:61365/buildings/app.html');
  await ready(page);
  await page.setInputFiles('[data-testid=example-input]', EX.slice(0, 2).map(p => path.resolve(p)));
  await page.waitForTimeout(4000);
  check(!(await page.getByTestId('consent').isVisible()), 'cached: no question after adding examples');
  await scanFolder(page);
  await page.waitForFunction(() => /Checked [1-9]|Starting on|Finished|were checked/.test(document.getElementById('pass2Note').textContent), null, { timeout: 180000 });
  check(!(await page.getByTestId('consent').isVisible()), 'cached: no question after choosing a folder; the detailed scan runs');
  const hf = reqs.filter(u => u.includes('huggingface') || u.includes('hf.co'));
  check(!hf.length, `cached: the building finder loaded without one request to Hugging Face ${hf.join(' ')}`);
  await shots(page, 'cached', 'scan2');
  check(!errors.length, `no page errors ${errors.join(' | ')}`);
  await ctx.close(); srv.close();
}
console.log(ok ? 'PASS' : 'FAIL');
process.exit(ok ? 0 : 1);
