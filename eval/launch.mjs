import { chromium } from '@playwright/test';
// A real GPU: headed Chromium with WebGPU on (headless WebKit has none).
export const launch = () => chromium.launch({ headless: false, args: ['--enable-unsafe-webgpu', '--enable-features=Vulkan,WebGPU', '--use-angle=metal'] });
export async function openPage(browser, base, ctxOpts = {}) {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 }, ...ctxOpts });
  const page = await ctx.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  await page.goto(base + '/buildings/');
  await page.waitForFunction(() => document.getElementById('loading').dataset.state, null, { timeout: 180000 });
  const state = await page.getAttribute('#loading', 'data-state');
  if (state !== 'ready') throw new Error('model did not load: ' + (await page.textContent('#loading')));
  return { ctx, page, errors };
}
