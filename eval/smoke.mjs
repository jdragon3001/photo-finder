import { chromium } from '@playwright/test';
const b = await chromium.launch({ headless: false, args: ['--enable-unsafe-webgpu', '--enable-features=Vulkan,WebGPU', '--use-angle=metal'] });
const p = await b.newPage();
p.on('console', m => console.log('console', m.text().slice(0, 300)));
p.on('pageerror', e => console.log('pageerror', e.message));
await p.goto('http://localhost:8780/buildings/app.html');
await p.waitForFunction(() => document.getElementById('loading').dataset.state, null, { timeout: 120000 });
console.log(await p.textContent('#loading'));
await b.close();
