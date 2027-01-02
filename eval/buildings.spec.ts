// C6: the user's job on the real page: add examples, name and save a profile, scan a 3,000-photo folder, mark yes/no,
// save a second profile, delete it, reload, and check nothing leaves the machine.
import { test, expect, chromium } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';
// @ts-ignore
import { startServer } from './serve.mjs';

process.chdir(path.dirname(new URL(import.meta.url).pathname));   // every path below, and serve.mjs, is relative to eval/
const ref = JSON.parse(fs.readFileSync((process.env.RES || 'results') + '/parity_ref.json', 'utf8'));
const entry = (shape: string, _trial: number) => ref.c6[shape];  // the first held-out shape-A trial whose harness top 20 has 18+ right (see refs.py)
const FILM = (process.env.RES || 'results') + '/film';

test('building style finder, end to end', async () => {
  fs.mkdirSync(FILM, { recursive: true });
  const srv = await startServer();
  const base = `http://127.0.0.1:${srv.port}`;
  const browser = await chromium.launch({ headless: false, args: ['--enable-unsafe-webgpu', '--enable-features=Vulkan,WebGPU', '--use-angle=metal'] });
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 }, recordVideo: { dir: FILM, size: { width: 1280, height: 900 } } });
  const page = await ctx.newPage();
  const requests: { url: string; method: string; post: string | null }[] = [];
  page.on('request', r => requests.push({ url: r.url(), method: r.method(), post: r.postData() }));
  const errors: string[] = [];
  page.on('pageerror', e => errors.push(e.message));

  await page.goto(base + '/buildings/app.html');
  await expect(page.getByTestId('model-status')).toHaveAttribute('data-state', 'ready', { timeout: 180000 });
  await page.screenshot({ path: `${FILM}/before.png` });

  const names = async () => (await page.evaluate(() => (window as any).__app.state().order)) as string[];
  const topNames = async (n = 20) => (await names()).slice(0, n);
  const scanFolder = async (folder: string) => {
    await page.evaluate(() => { (window as any).__lastScan = null; });
    await page.setInputFiles('[data-testid=folder-input]', path.resolve(folder));
    await page.waitForFunction(() => (window as any).__lastScan, null, { timeout: 900000 });
    await expect(page.getByTestId('scan-info')).toContainText('3,000 photos scanned');
  };

  // ---- profile 1: shape A (one building, four angles) ----
  const A = entry('A', 0);
  await page.setInputFiles('[data-testid=example-input]', A.examples.map((p: string) => path.resolve(p)));
  await expect(page.getByTestId('example')).toHaveCount(4, { timeout: 60000 });
  // the first example asks before the 1.2 GB building finder downloads, and nothing of it is fetched until the user agrees
  await expect(page.getByTestId('consent')).toBeVisible();
  const finderFiles = () => requests.filter(r => /huggingface\.co\/.*\/sam3\//.test(r.url)).length;
  expect(finderFiles()).toBe(0);
  await page.getByTestId('consent-download').click();
  await expect(page.getByTestId('consent')).toBeHidden();
  await expect.poll(finderFiles, { timeout: 60000 }).toBeGreaterThan(0);
  // after a reload before the download has finished, the page asks again on the next example: agree, as this user did
  const agreeIfAsked = async () => { if (await page.getByTestId('consent').waitFor({ timeout: 3000 }).then(() => true, () => false)) {
    await page.getByTestId('consent-download').click(); await expect(page.getByTestId('consent')).toBeHidden(); } };
  await page.getByTestId('profile-name').fill('Trial A building');
  await page.getByTestId('profile-save').click();
  await expect(page.getByTestId('profile-select').locator('option')).toHaveCount(2);
  await scanFolder(A.folder);
  await expect.poll(() => page.getByTestId('result').count(), { timeout: 30000 }).toBeGreaterThanOrEqual(20);
  const top = await topNames();
  const overlap = top.filter(n => A.top20.includes(n)).length;
  const rightCount = top.filter(n => A.labels[n] === 1).length;
  console.log(`A: top 20 shares ${overlap} with the harness; ${rightCount} right by the labels`);
  expect(overlap).toBeGreaterThanOrEqual(19);
  expect(rightCount).toBeGreaterThanOrEqual(18);
  await page.screenshot({ path: `${FILM}/after-search.png` });

  // ---- yes / no feedback ----
  const ranked = await names();
  const yes = ranked.slice(0, 40).filter(n => A.labels[n] === 1).slice(0, 5);
  const no = ranked.slice(0, 60).filter(n => A.labels[n] !== 1).slice(0, 5);
  expect(yes.length).toBe(5); expect(no.length).toBe(5);
  const clickMark = async (name: string, testid: string) => {
    while ((await page.locator(`[data-name="${name}"]`).count()) === 0) await page.getByTestId('load-more').click();
    const tile = page.locator(`[data-name="${name}"]`);
    await tile.scrollIntoViewIfNeeded();
    await tile.hover();
    await tile.getByTestId(testid).click();
  };
  for (const n of yes) await clickMark(n, 'mark-yes');
  for (const n of no) await clickMark(n, 'mark-no');
  await expect(page.locator('#markInfo')).toContainText('You marked 5 as yes and 5 as no.');
  const after = await topNames();
  const stillThere = no.filter(n => after.includes(n));
  console.log(`marked 5 yes and 5 no; "no" photos still in the top 20: ${stillThere.length}`);
  expect(stillThere).toEqual([]);
  const rightAfter = after.filter(n => A.labels[n] === 1).length;
  console.log(`after feedback ${rightAfter} of the top 20 are right`);
  await page.screenshot({ path: `${FILM}/after-feedback.png` });

  // ---- profile 2: shape C (four buildings, one photo each) ----
  // marks belong to profile 1: reload for a clean page; the folder scan is kept in the browser and comes back on its own
  const C = entry('C', 1);
  await page.reload();
  await expect(page.getByTestId('model-status')).toHaveAttribute('data-state', 'ready', { timeout: 180000 });
  await expect(page.getByTestId('scan-info')).toContainText('3,000 photos scanned', { timeout: 60000 });
  await page.setInputFiles('[data-testid=example-input]', C.examples.map((p: string) => path.resolve(p)));
  await expect(page.getByTestId('example')).toHaveCount(4, { timeout: 60000 });
  await agreeIfAsked();
  await page.getByTestId('profile-name').fill('Trial C four buildings');
  await page.getByTestId('profile-save').click();
  await expect(page.getByTestId('profile-select').locator('option')).toHaveCount(3);
  await expect.poll(() => page.getByTestId('result').count(), { timeout: 30000 }).toBeGreaterThanOrEqual(20);
  const topC = await topNames();
  const overlapC = topC.filter(n => C.top20.includes(n)).length;
  console.log(`C: top 20 shares ${overlapC} with the harness; ${topC.filter(n => C.labels[n] === 1).length} right`);
  expect(overlapC).toBeGreaterThanOrEqual(19);
  // no example photo is a result (examples are held out of the pool, and the page also drops near-identical photos)
  const exNames = new Set([...A.examples, ...C.examples].map((p: string) => path.basename(p)));
  for (const n of await names()) expect(exNames.has(n)).toBeFalsy();

  // ---- delete profile 2 ----
  await page.getByTestId('profile-select').selectOption('Trial C four buildings');
  await page.getByTestId('profile-delete').click();
  await expect(page.getByTestId('profile-select').locator('option')).toHaveCount(2);
  await expect(page.getByTestId('profile-select')).not.toContainText('Trial C');

  // ---- reload: profile 1 and the folder scans are still there ----
  await page.reload();
  await expect(page.getByTestId('model-status')).toHaveAttribute('data-state', 'ready', { timeout: 180000 });
  await expect(page.getByTestId('profile-select')).toContainText('Trial A building');
  const scans = await page.getByTestId('scan-select').locator('option').allTextContents();
  console.log('scans after reload:', scans.join(' | '));
  expect(scans.filter(s => s.includes('(3000)')).length).toBeGreaterThanOrEqual(1);
  await page.getByTestId('scan-select').selectOption({ index: 1 });
  await page.getByTestId('profile-select').selectOption('Trial A building');
  await agreeIfAsked();
  const A2 = path.basename(A.folder);
  await expect(page.getByTestId('result').first()).toBeVisible({ timeout: 30000 });
  await page.screenshot({ path: `${FILM}/after-reload.png` });

  // ---- nothing leaves the machine ----
  // own files, the onnxruntime-web code, and the models on Hugging Face (huggingface.co redirects each download to its *.hf.co CDN)
  const allowed = [new URL(base).host, 'cdn.jsdelivr.net', 'huggingface.co'];
  const okHost = h => allowed.includes(h) || h.endsWith('.hf.co');
  const bad = requests.filter(r => !r.url.startsWith('blob:') && !r.url.startsWith('data:') && (!okHost(new URL(r.url).host) || r.method !== 'GET' || r.post));
  const hosts = [...new Set(requests.filter(r => !r.url.startsWith('blob:') && !r.url.startsWith('data:')).map(r => new URL(r.url).host))];
  console.log(`${requests.length} requests to hosts: ${hosts.join(', ')}; disallowed: ${bad.length}`);
  expect(bad).toEqual([]);
  expect(errors).toEqual([]);
  await ctx.close();   // writes the film
  const vids = fs.readdirSync(FILM).filter(f => f.endsWith('.webm'));
  if (vids.length) fs.renameSync(path.join(FILM, vids[vids.length - 1]), path.join(FILM, 'c6-film.webm'));
  await browser.close();
  srv.close();
});
