// Renders the film frame by frame in headless Chromium (software WebGL is fine, just slow).
// usage: node film.js <siteDir> <outDir> [fps=24] [width=1920] [height=1080] [first=0] [last=end] [step=1]
// then:  ffmpeg -framerate 24 -i out/f%05d.jpg -c:v libx264 -crf 17 -pix_fmt yuv420p olympus.mp4
const { chromium } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const [site, outDir, fpsA, wA, hA, sA, eA, stA] = process.argv.slice(2);
const fps = +(fpsA || 24), W = +(wA || 1920), H = +(hA || 1080), step = +(stA || 1);
const types = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png' };
const srv = http.createServer((q, r) => {
  const f = path.join(site, decodeURIComponent(q.url.split('?')[0].replace(/\/$/, '/index.html')));
  fs.readFile(f, (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': types[path.extname(f)] || 'application/octet-stream' }); r.end(d); } });
}).listen(0, async () => {
  const b = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--disable-gpu-watchdog'] });
  const p = await b.newPage({ viewport: { width: 1280, height: 720 } });
  p.on('pageerror', e => console.log('[pageerror]', String(e).slice(0, 400)));
  p.on('console', m => { if (m.type() === 'error') console.log('[console]', m.text().slice(0, 300)); });
  const SITE = process.env.SITE || '';   // SITE=echus renders only the frames of that place, from its own terrain set
  await p.goto(`http://localhost:${srv.address().port}/olympus/${SITE ? '?site=' + SITE : ''}`);
  await p.waitForFunction(() => document.body.classList.contains('ready'), null, { timeout: 240000 });
  await p.addScriptTag({ path: path.join(__dirname, 'film_page.js') });
  const dur = await p.evaluate(() => window.FILM.DUR), N = Math.round(dur * fps);
  const i0 = +(sA || 0), i1 = Math.min(+(eA || N), N), t0 = Date.now();
  fs.mkdirSync(outDir, { recursive: true });
  for (let i = i0; i < i1; i += step) {
    const out = path.join(outDir, 'f' + String(i).padStart(5, '0') + '.jpg');
    if (fs.existsSync(out)) continue;
    if (await p.evaluate(t => window.FILM.siteAt(t), i / fps) !== SITE) continue;
    const url = await p.evaluate(({ t, W, H, fps }) => window.FILM.frame(t, { w: W, h: H, fps }), { t: i / fps, W, H, fps });
    fs.writeFileSync(out + '.tmp', Buffer.from(url.split(',')[1], 'base64')); fs.renameSync(out + '.tmp', out);
    if (((i - i0) / step) % 25 === 0) console.log(i + '/' + N, ((Date.now() - t0) / 1000).toFixed(0) + 's');
  }
  await b.close(); srv.close();
});
