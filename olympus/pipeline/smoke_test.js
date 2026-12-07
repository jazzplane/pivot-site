// Loads the viewer in headless Chromium and exercises presets, drag, minimap, play and the phone layout.
// usage: node smoke_test.js <siteDir> <outDir>
const { chromium } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const [site, outDir] = process.argv.slice(2);
const types = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png', '.jpg': 'image/jpeg' };
const srv = http.createServer((q, r) => {
  const f = path.join(site, decodeURIComponent(q.url.split('?')[0].replace(/\/$/, '/index.html')));
  fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': types[path.extname(f)] || 'application/octet-stream' }); r.end(d); } });
}).listen(0, async () => {
  const port = srv.address().port;
  const b = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--disable-gpu-watchdog'] });
  const run = async (name, vp, steps) => {
    const p = await b.newPage({ viewport: vp });
    p.on('console', m => { if (m.type() === 'error') console.log(`[${name} console]`, m.text().slice(0, 300)); });
    p.on('pageerror', e => console.log(`[${name} pageerror]`, String(e).slice(0, 300)));
    await p.goto(`http://localhost:${port}/olympus/`);
    await p.waitForFunction(() => document.body.classList.contains('ready'), null, { timeout: 240000 });
    await p.waitForTimeout(12000);
    await p.screenshot({ path: path.join(outDir, name + '_0.png'), timeout: 180000 });
    console.log(name, 'hud', await p.evaluate(() => ['r-dist','r-sky','r-skyd','r-elev','r-hor','r-sun'].map(i => document.getElementById(i).textContent).join(' | ')));
    let k = 1;
    for (const s of steps) { await s(p); await p.waitForTimeout(10000); await p.screenshot({ path: path.join(outDir, `${name}_${k++}.png`), timeout: 180000 });
      console.log(name, k - 1, await p.evaluate(() => document.getElementById('r-dist').textContent + ' | ' + document.getElementById('r-sky').textContent + ' | ' + document.getElementById('gl').width + 'x' + document.getElementById('gl').height)); }
    await p.close();
  };
  await run('desk', { width: 900, height: 560 }, [
    p => p.click('button:has-text("From orbit")'),
    async p => { await p.check('#c-ruler'); await p.click('button:has-text("10 km")'); },
    async p => { await p.uncheck('#c-ruler'); await p.mouse.move(450, 280); await p.mouse.down(); await p.mouse.move(300, 265, { steps: 5 }); await p.mouse.up(); },
    async p => { await p.mouse.click(900 - 14 - 8 - 60, 14 + 8 + 60); },
    async p => { await p.click('#b-play'); },
    async p => { await p.click('#b-play'); await p.click('#b-hide'); },
  ]);
  await run('phone', { width: 390, height: 780 }, [ p => p.click('button:has-text("At the foot")') ]);
  await b.close(); srv.close();
});
