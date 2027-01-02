// In the photo viewer the outline can be hidden, results can be saved, and saved photos or every photo above a percentage are copied to a folder.
import { ready, TUDOR, STREET60 } from './lib.mjs';
export const state = 'buildings';
const outFiles = page => page.evaluate(async () => { const d = await (await navigator.storage.getDirectory()).getDirectoryHandle('out', { create: true });
  const n = []; for await (const [k] of d.entries()) n.push(k); return n.sort(); });
export default async (page, story) => {
  await ready(page);
  await page.setInputFiles('[data-testid=example-input]', TUDOR.slice(0, 2));
  await page.getByTestId('consent-later').click({ timeout: 20000 }).catch(() => {});
  await page.waitForFunction(() => window.__app.state().examples === 2, null, { timeout: 300000 });
  await page.setInputFiles('[data-testid=folder-input]', STREET60);
  await page.waitForFunction(() => document.querySelectorAll('[data-testid=result]').length >= 20, null, { timeout: 900000, polling: 1000 });
  // the viewer: outline on, then hidden with O, then saved with S. This browser has no GPU, so the building finder cannot run here and
  // no photo has a building box: the walk draws one where the finder would, to see that O hides it.
  await page.locator('[data-testid=result]').first().click();
  await page.waitForSelector('#lightbox.open');
  await page.evaluate(() => { const c = document.getElementById('lightCause'); c.hidden = false; Object.assign(c.style, { left: '30%', top: '20%', width: '35%', height: '55%' }); document.getElementById('lightOutline').hidden = false; });
  await story(page, { title: 'Viewer with the outline', you: 'open a result', see: 'the outlined building and the Hide outline and Save buttons' });
  await page.keyboard.press('o');
  if (await page.locator('#lightCause').isVisible()) throw new Error('the outline is still visible after pressing O');
  await page.keyboard.press('s');
  await story(page, { title: 'Outline hidden, photo saved', you: 'press O, then S', see: 'the whole photo without the outline and dimming, and the button says Saved' });
  await page.keyboard.press('Escape');
  await page.locator('[data-testid=result]').nth(1).hover();
  await page.locator('[data-testid=result]').nth(1).getByTestId('save').click();
  await page.waitForFunction(() => document.querySelectorAll('.tile.saved').length === 2);
  // copying, into a folder of this browser's private storage in place of the folder picker
  await page.evaluate(() => { window.showDirectoryPicker = async () => (await navigator.storage.getDirectory()).getDirectoryHandle('out', { create: true }); });
  await page.getByTestId('copy-saved').click();
  await page.waitForFunction(() => /Copied 2 photos/.test(document.getElementById('toast').textContent), null, { timeout: 30000 });
  if ((await outFiles(page)).length !== 2) throw new Error(`expected 2 copied files, found ${(await outFiles(page)).length}`);
  await page.getByTestId('copy-pct').fill('0');
  const want = await page.evaluate(() => window.__app.pct(1000).filter(p => p >= 0).length);
  await page.getByTestId('copy-above').click();
  await page.waitForFunction(() => /Copied \d+ photos?/.test(document.getElementById('toast').textContent) && !/Copied 2 photos to out\.$/.test(document.getElementById('toast').textContent), null, { timeout: 60000 });
  const n = (await outFiles(page)).length, msg = await page.locator('#toast').textContent();
  if (n !== Math.max(want, 2)) throw new Error(`expected ${want} files in the folder, found ${n} (${msg})`);
  await story(page, { title: `Copied: ${msg}`, you: 'copy the 2 saved photos, then every photo at 0% or above', see: 'the toast counts what was copied and skips the 2 already there' });
  await page.reload();
  await ready(page);
  await page.setInputFiles('[data-testid=example-input]', TUDOR.slice(0, 2));
  await page.waitForFunction(() => document.querySelectorAll('.tile.saved').length === 2, null, { timeout: 120000 });
  await story(page, { title: 'Saved photos kept after a reload', you: 'reload and add the examples again', see: 'the same 2 photos still marked saved' });
};
