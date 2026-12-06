// usage: node render.js <siteDir> <outDir> '<json array of {name, ...still params}>'
const { chromium } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const [site, outDir, jobsArg] = process.argv.slice(2);
const jobs = JSON.parse(jobsArg.startsWith('@') ? fs.readFileSync(jobsArg.slice(1), 'utf8') : jobsArg);
const types = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png' };
const srv = http.createServer((q, r) => {
  const f = path.join(site, decodeURIComponent(q.url.split('?')[0].replace(/\/$/, '/index.html')));
  fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': types[path.extname(f)] || 'application/octet-stream' }); r.end(d); } });
}).listen(0, async () => {
  const port = srv.address().port;
  const b = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--disable-gpu-watchdog', '--disable-background-timer-throttling'] });
  const p = await b.newPage({ viewport: { width: 1280, height: 720 } });
  p.on('console', m => { if (m.type() === 'error' || m.type() === 'warning') console.log('[page]', m.text().slice(0, 600)); });
  p.on('pageerror', e => console.log('[pageerror]', String(e).slice(0, 600)));
  await p.goto(`http://localhost:${port}/olympus/`);
  try { await p.waitForFunction(() => document.body.classList.contains('ready'), null, { timeout: 180000 }); }
  catch (e) { console.log('not ready:', await p.evaluate(() => document.getElementById('load')?.textContent)); await b.close(); srv.close(); process.exit(1); }
  for (const j of jobs) {
    const { name, ...o } = j; const t0 = Date.now();
    const info = await p.evaluate(async o => { const r = await window.OM.still(o); return { r, png: document.getElementById('gl').toDataURL('image/png') }; }, o);
    fs.writeFileSync(path.join(outDir, name + '.png'), Buffer.from(info.png.split(',')[1], 'base64'));
    console.log(name, ((Date.now() - t0) / 1000).toFixed(1) + 's', JSON.stringify(info.r));
  }
  await b.close(); srv.close();
});
