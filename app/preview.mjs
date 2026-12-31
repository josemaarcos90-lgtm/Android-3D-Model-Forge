// Abre app/index.html num Chromium, avanca o idle quadro a quadro e salva imagens.
import {chromium} from 'playwright';
import fs from 'fs';
const browser = await chromium.launch({args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist']});
const page = await browser.newPage({viewport: {width: 540, height: 960}});
const errors = [];
page.on('pageerror', e => errors.push(e.message));
page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
await page.route('https://app.local/**', r => {
  const vrm = r.request().url().endsWith('.vrm');
  r.fulfill({contentType: vrm ? 'model/gltf-binary' : 'text/html', headers: {'access-control-allow-origin': '*'},
             body: fs.readFileSync(vrm ? 'out/katsumi.vrm' : 'app/index.html')});
});
await page.addInitScript(() => { window.manual = true; });
await page.goto('https://app.local/index.html');
await page.addStyleTag({content: 'html,body{background:#777!important}'});
await page.waitForFunction(() => window.step, null, {timeout: 300000});
fs.mkdirSync('out/frames', {recursive: true});
const png = () => page.evaluate(() => { step(0); return document.querySelector('canvas').toDataURL(); });
for (let i = 0; i < 192; i++) {   // 16 s a 12 quadros por segundo
  await page.evaluate(() => { step(1 / 24); step(1 / 24); });
  fs.writeFileSync(`out/frames/${String(i + 1).padStart(4, '0')}.png`, Buffer.from((await png()).split(',')[1], 'base64'));
}
fs.writeFileSync('out/report.json', JSON.stringify({errors}, null, 1));
await browser.close();
if (errors.length) { console.log(errors.join('\n')); process.exit(1); }
