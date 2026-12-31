// Abre app/index.html num Chromium, avanca o idle quadro a quadro e salva imagens.
import {chromium} from 'playwright';
import fs from 'fs';
const browser = await chromium.launch({args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist']});
const page = await browser.newPage({viewport: {width: 480, height: 960}, hasTouch: true});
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
for (let i = 0; i < 96; i++) {   // 16 s a 12 quadros por segundo
  await page.evaluate(() => { step(1 / 24); step(1 / 24); });
  fs.writeFileSync(`out/frames/${String(i + 1).padStart(4, '0')}.png`, Buffer.from((await png()).split(',')[1], 'base64'));
}
// pinca simulada: afastar os dedos aumenta, juntar diminui
const zooms = [];
fs.mkdirSync('out/zoom', {recursive: true});
const pinch = (from, to) => page.evaluate(([from, to]) => {
  const fire = (type, gap) => {
    const t = [0, 1].map(i => new Touch({identifier: i, target: document.body, clientX: 270 + (i ? gap : -gap) / 2, clientY: 400}));
    dispatchEvent(new TouchEvent(type, {touches: t, cancelable: true}));
  };
  fire('touchstart', from);
  for (let k = 1; k <= 20; k++) fire('touchmove', from + (to - from) * k / 20);
  dispatchEvent(new TouchEvent('touchend', {touches: [], cancelable: true}));
  step(0);
  return [window.dbg.camera.position.z, document.querySelector('canvas').toDataURL()];
}, [from, to]);
let z = 0;
for (const [from, to] of [[100, 100], [100, 180], [100, 300], [300, 40]]) {
  const [dist, url] = await pinch(from, to);
  zooms.push(+dist.toFixed(2));
  fs.writeFileSync(`out/zoom/${++z}.png`, Buffer.from(url.split(',')[1], 'base64'));
}
fs.writeFileSync('out/report.json', JSON.stringify({zooms, errors}, null, 1));
await browser.close();
if (errors.length) { console.log(errors.join('\n')); process.exit(1); }
