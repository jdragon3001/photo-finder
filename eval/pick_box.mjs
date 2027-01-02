// Drawing a box in the building chooser, in the real page, with the mouse (1280 px) and with touch (390 px). A fresh browser (models
// served from the local copy of the pinned files) agrees to the building finder and adds the Prague square photo, where the finder
// outlines three buildings but misses the Gothic house in the centre and the buildings on both edges.
// Checks: a box over the missed centre house becomes a chosen building of its own; a box that frames an outlined building chooses that
// outline instead; a tap on a box removes it; a touch drag on a narrow screen draws a box over the right-edge building; "Use the whole
// photo" brings back the whole-photo fingerprint bit for bit. Screenshots: results/v2/film/box-*.png.
//   node pick_box.mjs
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { startServer } from './serve.mjs';
import { launch, allowDownloads } from './launch.mjs';

const say = (...a) => process.stdout.write(a.join(' ') + '\n');
const FILM = 'results/v2/film', LOCAL = process.env.MODELS_DIR || path.resolve('../../../../web/buildings/models');
const EX = 'data/v2/wide/img/009db35fe02ef4.jpg';
// parts of the photo, as fractions of its width and height, that the finder does not outline (seen in pick-1-outlines-desktop.png)
const CENTRE_HOUSE = [0.395, 0.70, 0.505, 0.985], RIGHT_EDGE = [0.905, 0.43, 0.995, 0.985];
let ok = true;
const check = (cond, what) => { say(`${cond ? 'ok  ' : 'FAIL'} ${what}`); if (!cond) ok = false; };
const models = http.createServer((req, res) => {
  const f = path.join(LOCAL, decodeURIComponent(new URL(req.url, 'http://x').pathname));
  if (!f.startsWith(LOCAL) || !fs.existsSync(f)) return res.writeHead(404).end();
  res.writeHead(200, { 'access-control-allow-origin': '*', 'content-length': fs.statSync(f).size });
  fs.createReadStream(f).pipe(res);
});
await new Promise(r => models.listen(0, '127.0.0.1', r));
const srv = await startServer();
const browser = await launch();
const shot = async (page, name) => { await page.waitForTimeout(400); await page.screenshot({ path: `${FILM}/box-${name}.png` }); };
const canvasBox = async page => { await page.getByTestId('pick-canvas').evaluate(c => c.scrollIntoView({ block: 'end' })); await page.waitForTimeout(300); return page.getByTestId('pick-canvas').boundingBox(); };
const toScreen = (b, f) => [b.x + f[0] * b.width, b.y + f[1] * b.height, b.x + f[2] * b.width, b.y + f[3] * b.height];
const state = page => page.evaluate(() => ({ ex: window.__app.examples()[0], st: window.__app.state() }));
try {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: 2, hasTouch: true });
  await ctx.route(/huggingface\.co\/hubber3001\/find-buildings-models\/resolve\/[0-9a-f]+\/(.+)$/, (route, req) =>
    route.fulfill({ status: 302, headers: { location: `http://127.0.0.1:${models.address().port}/${req.url().match(/resolve\/[0-9a-f]+\/(.+)$/)[1]}`, 'access-control-allow-origin': '*' } }));
  const page = await ctx.newPage();
  allowDownloads(page);
  const errors = []; page.on('pageerror', e => errors.push(e.message));
  page.on('console', m => { if (/box|Error/i.test(m.text()) && !/onnxruntime|W:onnx/.test(m.text())) say('  console:', m.text().slice(0, 300)); });
  await page.goto(`http://127.0.0.1:${srv.port}/buildings/app.html`);
  await page.waitForFunction(() => document.getElementById('loading').dataset.state === 'ready', null, { timeout: 300000 });
  await page.setInputFiles('[data-testid=example-input]', [path.resolve(EX)]);
  await page.waitForFunction(() => window.__app.state().outlines?.[0] && window.__app.state().picker === 0, null, { timeout: 600000 });
  await page.waitForTimeout(800);
  const text = await page.textContent('[data-testid=pick-text]');
  say('chooser text:', text);
  check(/drag a box/.test(text), 'the chooser says in one sentence that a box can be drawn');
  const { ex: ex0 } = await state(page);

  // 1. mouse: a box over the centre house, which has no outline
  let b = await canvasBox(page), [x0, y0, x1, y1] = toScreen(b, CENTRE_HOUSE);
  await page.mouse.move(x0, y0); await page.mouse.down(); await page.mouse.move((x0 + x1) / 2, (y0 + y1) / 2, { steps: 5 }); await page.mouse.move(x1, y1, { steps: 5 });
  await shot(page, '0-dragging-desktop');
  await page.mouse.up();
  await page.waitForFunction(() => window.__app.examples()[0].boxes.length === 1, null, { timeout: 30000 });
  await page.waitForTimeout(500);
  let { ex, st } = await state(page);
  check(ex.pick.length === 0 && ex.boxes.length === 1, `a box over the centre house is its own building (outlines chosen ${ex.pick.length}, boxes ${ex.boxes.length})`);
  check(ex.emb.some((v, i) => v !== ex.whole[i]), 'the example fingerprint is now the boxed building');
  say('box in photo pixels:', JSON.stringify(ex.boxes[0]), '| tag:', await page.textContent('[data-testid=example-tag]'));
  say('chooser text:', await page.textContent('[data-testid=pick-text]'));
  await shot(page, '1-drawn-desktop');

  // 2. a box that frames outlined building 0 chooses that outline, not a new box
  const o = st.outlines[0], f0 = [o.boxes[0][0] / o.W, o.boxes[0][1] / o.H, o.boxes[0][2] / o.W, o.boxes[0][3] / o.H];
  b = await canvasBox(page); [x0, y0, x1, y1] = toScreen(b, f0);
  await page.mouse.move(x0 + 2, y0 + 2); await page.mouse.down(); await page.mouse.move(x1 - 2, y1 - 2, { steps: 8 }); await page.mouse.up();
  await page.waitForTimeout(800);
  ({ ex } = await state(page));
  check(ex.pick.includes(0) && ex.boxes.length === 1, `a box framing outlined building 0 chose that outline (outlines ${JSON.stringify(ex.pick)}, boxes ${ex.boxes.length})`);
  await shot(page, '2-outline-and-box-desktop');

  // 3. a tap inside the drawn box removes it
  b = await canvasBox(page); [x0, y0, x1, y1] = toScreen(b, CENTRE_HOUSE);
  await page.mouse.click((x0 + x1) / 2, (y0 + y1) / 2);
  await page.waitForTimeout(600);
  ({ ex } = await state(page));
  check(ex.boxes.length === 0 && ex.pick.includes(0), `a tap on the box removed it (boxes ${ex.boxes.length}, outline 0 still chosen)`);

  // 4. touch on a narrow screen: drag a box over the right-edge building
  await page.setViewportSize({ width: 390, height: 844 });
  await page.waitForTimeout(800);
  await page.getByTestId('pick-canvas').scrollIntoViewIfNeeded();
  b = await canvasBox(page); [x0, y0, x1, y1] = toScreen(b, RIGHT_EDGE);
  const cdp = await ctx.newCDPSession(page);
  await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x: x0, y: y0 }] });
  for (let s = 1; s <= 8; s++) await cdp.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: [{ x: x0 + (x1 - x0) * s / 8, y: y0 + (y1 - y0) * s / 8 }] });
  await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
  await page.waitForFunction(() => window.__app.examples()[0].boxes.length === 1, null, { timeout: 30000 }).catch(() => {});
  await page.waitForTimeout(600);
  ({ ex } = await state(page));
  check(ex.boxes.length === 1 && ex.boxes[0][0] > 0.8 * o.W, `a touch drag drew a box over the right-edge building (${JSON.stringify(ex.boxes[0])})`);
  await shot(page, '3-touch-narrow');
  // a touch tap on that box removes it
  await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x: (x0 + x1) / 2, y: (y0 + y1) / 2 }] });
  await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
  await page.waitForTimeout(600);
  ({ ex } = await state(page));
  check(ex.boxes.length === 0, 'a touch tap on the box removed it');

  // 5. the whole photo again, bit for bit
  await page.setViewportSize({ width: 1280, height: 900 }); await page.waitForTimeout(500);
  await page.getByTestId('pick-whole').click();
  await page.waitForTimeout(600);
  ({ ex } = await state(page));
  check(ex.pick.length === 0 && ex.boxes.length === 0 && ex.emb.every((v, i) => v === ex0.whole[i]), '"Use the whole photo" brings back the whole-photo fingerprint, bit for bit');

  // 6. a box still being read when "Use the whole photo" is pressed is dropped, so the whole photo stays
  const reopen = async () => { await page.locator('[data-testid=example] img').first().click(); await page.waitForFunction(() => window.__app.state().picker === 0); await page.waitForTimeout(500); };
  const drawFast = async () => { const bb = await canvasBox(page), [a0, b0, a1, b1] = toScreen(bb, CENTRE_HOUSE);
    await page.mouse.move(a0, b0); await page.mouse.down(); await page.mouse.move(a1, b1, { steps: 4 }); await page.mouse.up(); };
  await reopen(); await drawFast();
  const reading = /Reading the box you drew/.test(await page.textContent('[data-testid=pick-text]'));
  await page.getByTestId('pick-whole').click();
  await page.waitForTimeout(4000);
  ({ ex } = await state(page));
  check(reading && ex.boxes.length === 0 && ex.emb.every((v, i) => v === ex0.whole[i]), `a box still being read (${reading ? 'it was' : 'it was not'}) when "Use the whole photo" is pressed is dropped; the whole photo stays bit for bit`);
  // 7. a box still being read when Done closes the chooser is kept and the example tag follows
  await reopen(); await drawFast();
  await page.getByTestId('pick-done').click();
  await page.waitForFunction(() => window.__app.examples()[0].boxes.length === 1, null, { timeout: 30000 }).catch(() => {});
  await page.waitForTimeout(800);
  ({ ex } = await state(page));
  const tag = await page.textContent('[data-testid=example-tag]');
  check(ex.boxes.length === 1 && tag === 'One building' && await page.evaluate(() => document.getElementById('picker').hidden), `a box read after Done is kept with the chooser closed (boxes ${ex.boxes.length}, tag "${tag}")`);
  check(!errors.length, `no page errors ${errors.join(' | ')}`);
} catch (e) { say('FAIL', e.message); ok = false; }
await browser.close(); srv.close(); models.close();
say(ok ? 'PASS' : 'FAIL');
process.exit(ok ? 0 : 1);
