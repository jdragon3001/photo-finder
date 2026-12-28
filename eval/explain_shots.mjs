// Screenshots of the "what caused the match" display on the fingerprints explain_ab.mjs saved: for each pick, the result tile and the
// opened photo, at a desktop width and a narrow (phone) width, both at device pixel ratio 2. The folder is chosen again first, so the
// opened view shows the original photo, as for a researcher in the same visit. Then an EXIF test folder (the same photos stored
// rotated with an orientation tag, beside upright copies) is scanned with pass 2, to see that boxes follow the shown orientation.
//   node explain_shots.mjs picks.json [exif_folder]
import fs from 'node:fs';
import path from 'node:path';
import { open, useFolderScan, loadProfile, FOLDER, SETS } from './explain_ab.mjs';

const say = (...a) => process.stdout.write(a.join(' ') + '\n');
const picks = JSON.parse(fs.readFileSync(process.argv[2], 'utf8')), EXIF = process.argv[3];
const OUT = 'results/v2/film';
const n = name => SETS.find(s => s[0] === name)[1].length;
const b = await open();
const { page } = b;
async function showTile(p) {
  for (let k = 0; k < 80 && !(await page.locator(`[data-testid=result][data-name="${p}"]`).count()); k++) await page.click('#more');
  const t = page.locator(`[data-testid=result][data-name="${p}"]`);
  await t.scrollIntoViewIfNeeded(); await page.waitForTimeout(400);
  return t;
}
async function openShot(t, file) {
  await t.click({ position: { x: 20, y: 60 } });
  await page.waitForFunction(() => { const i = document.getElementById('lightImg'); return i.complete && i.naturalWidth > 0; });
  await page.waitForTimeout(400);
  await page.screenshot({ path: file });
  const cap = await page.textContent('#lightCap');
  await page.click('#lightbox');
  return cap;
}
try {
  await useFolderScan(page);
  await page.setInputFiles('[data-testid=folder-input]', path.resolve(FOLDER));   // the originals for the opened view
  await page.waitForFunction(() => window.__lastScan, null, { timeout: 600000, polling: 1000 });
  await page.waitForFunction(() => window.__pass2?.finished, null, { timeout: 600000, polling: 1000 });
  for (const [w, h, tag] of [[1280, 900, 'desktop'], [390, 844, 'narrow']]) {
    await page.setViewportSize({ width: w, height: h });
    let last = '';
    for (const pk of picks) {
      if (tag === 'narrow' && !pk.narrow) continue;
      if (pk.set !== last) { await loadProfile(page, `ab ${pk.set}`, n(pk.set)); last = pk.set; }
      const t = await showTile(pk.path);
      const title = await t.getAttribute('title'), kind = await t.getAttribute('data-match');
      if (tag === 'desktop') await t.screenshot({ path: `${OUT}/why-${pk.label}-tile.png` });
      if (pk.grid) { await t.evaluate(el => el.scrollIntoView({ block: 'center' })); await page.waitForTimeout(300); await page.screenshot({ path: `${OUT}/why-${pk.label}-grid-${tag}.png` }); }
      const cap = await openShot(t, `${OUT}/why-${pk.label}-open-${tag}.png`);
      say(`${tag} ${pk.label}: ${pk.set} / ${pk.path} rank ${await t.getAttribute('data-rank')}, tile says ${kind}: "${title}"; opened: "${cap}"`);
    }
  }
  if (EXIF) {
    await page.setViewportSize({ width: 1280, height: 900 });
    await loadProfile(page, `ab ${picks[0].set}`, n(picks[0].set));
    await page.evaluate(() => { window.__lastScan = null; window.__pass2 = null; });
    await page.setInputFiles('[data-testid=folder-input]', path.resolve(EXIF));
    await page.waitForFunction(() => window.__lastScan, null, { timeout: 600000, polling: 1000 });
    // before the detailed scan has reached these photos: no outline and no label may show
    await page.locator('[data-testid=grid]').scrollIntoViewIfNeeded();
    const early = await page.evaluate(() => ({ p2: window.__pass2, tiles: [...document.querySelectorAll('[data-testid=result]')].map(t => [t.dataset.name, t.dataset.match || null, !!t.querySelector('.cause'), t.title]) }));
    await page.screenshot({ path: `${OUT}/why-pending-desktop.png` });
    say(`before pass 2 (${JSON.stringify(early.p2)}): ${JSON.stringify(early.tiles)}`);
    await page.waitForFunction(() => window.__pass2?.finished, null, { timeout: 900000, polling: 2000 });
    for (const [set, file] of [[picks[0].set, 'exif-grid']]) {
      await page.waitForTimeout(800);
      await page.locator('[data-testid=grid]').scrollIntoViewIfNeeded();
      await page.screenshot({ path: `${OUT}/why-${file}-desktop.png` });
      const why = await page.evaluate(() => window.__app.why(100));
      say(`exif folder, ${set}: ${JSON.stringify(why.map(w => [w.path, w.kind, w.box?.slice(0, 4), w.W, w.H]))}`);
      for (const w of why) {
        const t = await showTile(w.path);
        const cap = await openShot(t, `${OUT}/why-exif-${path.basename(w.path, '.jpg')}-open.png`);
        say(`  ${w.path}: ${cap}`);
      }
    }
  }
  if (b.errors.length) say('page errors', b.errors);
} finally { await b.close(); }
