// The "what caused the match" display must leave the ranking bit-identical. On a copy of the hand-crop browser profile (the 1,293-photo
// dev folder with pass 2 done, see handcrop_page.mjs), example sets are added once and saved as fingerprints with their examples'
// detail crops, with and without yes/no marks, so every later run ranks from identical inputs (no second SAM 3 run, which is not
// bit-repeatable). Then the page ranks each fingerprint twice in fresh browsers: once with app.js as committed before the display
// (git show <rev>:web/buildings/app.js, served by a route) and once with the working copy. Every photo's place must be equal.
//   node explain_ab.mjs build            # add the sets, save the fingerprints, dump each set's winners (cache/explain/why.json)
//   node explain_ab.mjs ab [rev]         # rank every fingerprint with the old and the new app.js; results/v2/explain_ab.json
import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { chromium } from '@playwright/test';
import { startServer } from './serve.mjs';
const say = (...a) => process.stdout.write(a.join(' ') + '\n');

export const PROFILE = process.env.PROFILE || path.resolve('cache/explain_profile');
export const FOLDER = 'data/v2/folders/handcrop_dev', SCAN = 'handcrop_dev';
const ref = JSON.parse(fs.readFileSync('results/v2/handcrop_dev_ref.json', 'utf8'));
const crops = n => ref.sets.find(s => s.name === n).examples.map(e => e.crop);
const sources = n => ref.sets.find(s => s.name === n).examples.map(e => e.source);
// rule on and off, crops of columns and of buildings, and two sets of whole source photos (as a researcher's street photos)
export const SETS = [
  ['corinthian tight 00', crops('corinthian tight 00')], ['ionic columns 00', crops('ionic columns 00')],
  ['hindu_temple tight 00', crops('hindu_temple tight 00')], ['doric loose 00', crops('doric loose 00')],
  ['romanesque group 00', crops('romanesque group 00')], ['queen_anne loose 00', crops('queen_anne loose 00')],
  ['mughal loose 00', crops('mughal loose 00')], ['art_nouveau loose 00', crops('art_nouveau loose 00')],
  ['queen_anne photos', sources('queen_anne group 00')], ['romanesque photos', sources('romanesque loose 00')],
];

export async function open(appJs, opts = {}) {
  const srv = await startServer(+(process.env.PORT || 61365));   // the origin whose IndexedDB holds the folder's scans in that profile
  const ctx = await chromium.launchPersistentContext(PROFILE, { headless: false, viewport: { width: 1280, height: 900 }, deviceScaleFactor: 2,
    args: ['--enable-unsafe-webgpu', '--enable-features=Vulkan,WebGPU', '--use-angle=metal'], ...opts });
  if (appJs) await ctx.route('**/buildings/app.js', async route => { const r = await route.fetch(); await route.fulfill({ response: r, body: appJs }); });
  const page = ctx.pages()[0] || await ctx.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  page.on('framenavigated', f => { if (f === page.mainFrame()) say('  navigated:', f.url()); });
  page.on('response', r => { if (r.status() >= 400) say('  http', r.status(), r.url().slice(0, 160)); });
  page.on('crash', () => say('  page crashed'));
  page.on('console', m => { if (m.type() === 'error' && !/onnxruntime|W:onnx/.test(m.text())) say('  console:', m.text().slice(0, 300)); });
  await page.goto(`http://127.0.0.1:${srv.port}/buildings/app.html`);
  await ready(page);
  return { srv, ctx, page, errors, close: async () => { await ctx.close(); srv.close(); } };
}
async function ready(page) {
  await page.waitForFunction(() => document.getElementById('loading').dataset.state === 'ready', null, { timeout: 300000 });
  await page.waitForFunction(() => document.querySelectorAll('#scanSelect option').length > 1 && window.__app, null, { timeout: 60000 });
}
export async function useFolderScan(page) {
  if (await page.inputValue('#scanSelect') !== SCAN) await page.selectOption('#scanSelect', SCAN);
  await page.waitForFunction(s => window.__app?.state().scan === s, SCAN, { timeout: 120000 });
}
export async function loadProfile(page, name, n) {
  await page.selectOption('#profileSelect', name);
  await page.waitForFunction(([nm, k]) => document.getElementById('profileName').value === nm && window.__app.state().examples === k, [name, n], { timeout: 60000 });
  await page.waitForTimeout(300);
}

const cmd = process.argv[2];
if (cmd === 'build') {
  if (!fs.existsSync(PROFILE)) execFileSync('cp', ['-cR', path.resolve('cache/handcrop_profile'), PROFILE]);   // a clone: the original stays as it was
  const b = await open();
  const why = {};
  try {
    const { page } = b;
    await useFolderScan(page);
    for (const [name, files] of SETS) {
      await page.reload(); await ready(page); await useFolderScan(page);   // a clean page: no examples, marks or fingerprint name left over
      await page.setInputFiles('[data-testid=example-input]', files.map(f => path.resolve(f)));
      await page.waitForFunction(n => window.__app.state().examples === n, files.length, { timeout: 60000 });
      await page.waitForFunction(() => { const s = window.__app.state(); return s.exampleDetails.length && s.exampleDetails.every(Boolean); }, null, { timeout: 300000 });
      await page.waitForTimeout(300);
      await page.fill('#profileName', `ab ${name}`); await page.click('#saveProfile');
      await page.waitForTimeout(300);
      const st = await page.evaluate(() => window.__app.state());
      why[name] = { files, detail: st.detail, why: await page.evaluate(() => window.__app.why(1e9)) };
      // the same examples with two yes marks and one no mark (saved under their own name as they are made)
      await page.fill('#profileName', `ab ${name} marked`); await page.click('#saveProfile');
      await page.waitForTimeout(300);
      await page.evaluate(() => {   // yes on the current results 2 and 4, then no on the best result not marked yes (re-read after each mark)
        const at = r => document.querySelector(`[data-testid=result][data-rank="${r}"]`);
        at(2).querySelector('[data-testid=mark-yes]').click(); at(4).querySelector('[data-testid=mark-yes]').click();
        document.querySelector('[data-testid=result]:not(.yes) [data-testid=mark-no]').click();
      });
      await page.waitForFunction(() => { const s = window.__app.state(); return s.marks.yes === 2 && s.marks.no === 1; });
      await page.waitForTimeout(500);
      const c = why[name].why.slice(0, 40).reduce((a, w) => (a[w.kind ?? 'pending'] = (a[w.kind ?? 'pending'] || 0) + 1, a), {});
      say(`${name}: detail ${st.detail ? 'on' : 'off'}; top 40 matched on: ${JSON.stringify(c)}`);
    }
    if (b.errors.length) say('page errors', b.errors);
  } finally { await b.close(); }
  fs.mkdirSync('cache/explain', { recursive: true });
  fs.writeFileSync('cache/explain/why.json', JSON.stringify(why));
} else if (cmd === 'ab') {
  const rev = process.argv[3] || 'HEAD';
  const old = execFileSync('git', ['show', `${rev}:web/buildings/app.js`], { encoding: 'utf8' });
  const runs = {};
  for (const [label, js] of [['old', old], ['new', null], ['old again', old]]) {
    const b = await open(js);
    try {
      const { page } = b;
      await useFolderScan(page);
      runs[label] = {};
      for (const [name, files] of SETS) for (const p of [`ab ${name}`, `ab ${name} marked`]) {
        await loadProfile(page, p, files.length);
        const st = await page.evaluate(() => window.__app.state());
        runs[label][p] = { detail: st.detail, marks: st.marks, order: st.order };
      }
      if (b.errors.length) throw new Error('page errors: ' + b.errors.join('; '));
    } finally { await b.close(); }
  }
  let ok = true; const out = { rev, profiles: {} };
  for (const p of Object.keys(runs.old)) {
    const a = runs.old[p], n = runs.new[p], a2 = runs['old again'][p];
    const same = a.order.length === n.order.length && a.order.every((x, i) => x === n.order[i]) && a.detail === n.detail;
    const repeat = a.order.every((x, i) => x === a2.order[i]);
    out.profiles[p] = { photos: a.order.length, detail: a.detail, marks: a.marks, identical: same, oldRepeatable: repeat };
    say(`${p}: ${a.order.length} photos, detail ${a.detail ? 'on' : 'off'}, marks ${a.marks.yes}/${a.marks.no}: ${same ? 'identical order' : 'ORDER DIFFERS'}${repeat ? '' : ' (old run not repeatable)'}`);
    if (!same || !repeat) ok = false;
  }
  out.pass = ok;
  fs.writeFileSync('results/v2/explain_ab.json', JSON.stringify(out, null, 1));
  say(ok ? 'PASS: every photo in the same place' : 'FAIL');
  process.exit(ok ? 0 : 1);
}
