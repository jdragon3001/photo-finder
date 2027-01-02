// Pass 2 speed in the real page, old against new, in one browser: the committed page (git HEAD) and the working copy, each on its own
// origin (so each keeps its own model cache and IndexedDB), take turns scanning the same folder: old, new, new, old, old, new, ...
// Each run starts from an empty IndexedDB, adds the pass2_ref examples, scans the folder and times pass 2 at its steady rate (from the
// second photo to the last, so the GPU warm-up of the first photo is left out). Taking turns cancels other programs' GPU use.
//   node page_ab.mjs [folder=cache/p2sub50] [rounds=2]
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { execSync } from 'node:child_process';
import { launch } from './launch.mjs';

const ref = JSON.parse(fs.readFileSync('results/v2/pass2_ref.json', 'utf8'));
const folder = path.resolve(process.argv[2] || 'cache/p2sub50'), ROUNDS = +(process.argv[3] || 2);
const old = fs.mkdtempSync(path.join(os.tmpdir(), 'pageab-'));
execSync(`git archive HEAD web | tar -x -C ${old}`, { cwd: path.resolve('..') });
process.env.WEBROOT = path.join(old, 'web');
const srvOld = await (await import('./serve.mjs?old')).startServer();
delete process.env.WEBROOT;
const srvNew = await (await import('./serve.mjs?new')).startServer();
const browser = await launch();
const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
const res = { old: [], new: [] };
async function one(kind) {
  const base = `http://127.0.0.1:${(kind === 'old' ? srvOld : srvNew).port}`;
  const page = await ctx.newPage();
  page.on('pageerror', e => console.log(`  [${kind}] pageerror`, e.message));
  await page.goto(base + '/nothing');
  await page.evaluate(() => new Promise(r => { const q = indexedDB.deleteDatabase('find-buildings-3'); q.onsuccess = q.onerror = q.onblocked = r; }));
  await page.goto(base + '/buildings/app.html');
  await page.waitForFunction(() => document.getElementById('loading').dataset.state === 'ready', null, { timeout: 180000 });
  await page.setInputFiles('[data-testid=example-input]', ref.examples.map(p => path.resolve(p)));
  await page.waitForFunction(n => window.__app.state().examples === n, ref.examples.length, { timeout: 60000 });
  await page.setInputFiles('[data-testid=folder-input]', folder);
  let t2 = 0, d2 = 0, last;
  for (;;) {
    const p = await page.evaluate(() => window.__pass2);
    if (p && p.done >= 2 && !t2) { t2 = Date.now(); d2 = p.done; }
    if (p?.finished) { last = p; break; }
    await page.waitForTimeout(250);
  }
  const rate = (Date.now() - t2) / 1000 / (last.total - d2);
  res[kind].push(rate);
  console.log(`  ${kind}: ${last.total} photos, steady ${rate.toFixed(3)} s per photo (whole pass 2 ${(last.secs / last.total).toFixed(3)} s per photo)`);
  await page.close();
}
try {
  await one('old'); await one('new');   // first visit of each origin downloads the models; these two runs are not counted
  res.old = []; res.new = [];
  for (let r = 0; r < ROUNDS; r++) for (const k of r % 2 ? ['new', 'old', 'old', 'new'] : ['old', 'new', 'new', 'old']) await one(k);
} finally { await browser.close(); srvOld.close(); srvNew.close(); fs.rmSync(old, { recursive: true, force: true }); }
const mean = v => v.reduce((a, b) => a + b, 0) / v.length;
console.log(`old ${res.old.map(v => v.toFixed(3)).join(', ')} -> mean ${mean(res.old).toFixed(3)} s per photo`);
console.log(`new ${res.new.map(v => v.toFixed(3)).join(', ')} -> mean ${mean(res.new).toFixed(3)} s per photo; new/old ${(mean(res.new) / mean(res.old)).toFixed(3)}`);
