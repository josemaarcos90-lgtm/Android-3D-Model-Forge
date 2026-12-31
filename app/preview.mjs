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
for (let i = 0; i < 96; i++) {   // 16 s a 12 quadros por segundo
  await page.evaluate(() => { step(1 / 24); step(1 / 24); });
  fs.writeFileSync(`out/frames/${String(i + 1).padStart(4, '0')}.png`, Buffer.from((await png()).split(',')[1], 'base64'));
}
// closeups das maos: frente e tres quartos, em varios momentos do idle
fs.mkdirSync('out/hands', {recursive: true});
let n = 0;
for (const tuck of [0.35, 0.6, 0.85, 1.1]) {
  await page.evaluate(tuck => { window.thumbTuck = tuck; for (let i = 0; i < 40; i++) step(1 / 24); }, tuck);
  for (const [side, yaw] of [['left', 0], ['right', 0], ['left', -1.5], ['right', 1.5]]) {
    const url = await page.evaluate(([side, yaw]) => {
      const {vrm, camera} = window.dbg;
      vrm.scene.rotation.y = yaw; step(0);
      vrm.scene.updateMatrixWorld(true);
      const e = vrm.humanoid.getRawBoneNode(side + 'Hand').matrixWorld.elements;
      const old = camera.position.clone();
      camera.position.set(e[12], e[13] - 0.02, e[14] + 0.9); camera.lookAt(e[12], e[13] - 0.02, e[14]); camera.updateMatrixWorld();
      step(0);
      const u = document.querySelector('canvas').toDataURL();
      vrm.scene.rotation.y = 0; camera.position.copy(old); camera.lookAt(0, old.y, 0);
      return u;
    }, [side, yaw]);
    fs.writeFileSync(`out/hands/${String(++n).padStart(2, '0')}.png`, Buffer.from(url.split(',')[1], 'base64'));
  }
}
fs.writeFileSync('out/report.json', JSON.stringify({errors}, null, 1));
await browser.close();
if (errors.length) { console.log(errors.join('\n')); process.exit(1); }
