// Runs inside the viewer page (injected by film.js). Defines the film: camera path and the
// diagram overlays, drawn with canvas 2D on top of the ray-traced frame. All geometry in the
// overlays is projected from the same map coordinates and camera as the render.
window.FILM = (() => {
  const OM = window.OM, M = OM.meta, T = M.track, D2R = Math.PI / 180;
  const SITE = new URLSearchParams(location.search).get('site') || '';
  const ECHUS = { d: 8, pitch: 8, fov: 45, lt: 16.8, ls: 90, rulerKm: 5, lines: ['Echus Chasma, south wall', '4.5 km from floor to rim, in 9 km.', "Often called the tallest cliffs on Mars. Steeper than Olympus at 27°, but half the height, and no sheer face over about 125 m."] };
  const LT = SITE ? ECHUS.lt : 9.0, LS = SITE ? ECHUS.ls : 90, TAU = 0.25, YAW = T.az;
  const U = [Math.sin(YAW * D2R), Math.cos(YAW * D2R)], Nr = [U[1], -U[0]];      // along track, to the right of it
  const SHOTS = { A: [0, 7], push: [7, 12], B: [12, 25], down: [25, 36], run: [36, 88], end: [88, 99], echus: [99, 109] };
  const DUR = SHOTS.echus[1];
  // the last shot is another place (Echus Chasma), rendered from its own terrain set: film.js loads ?site=echus for it
  const siteAt = t => t >= SHOTS.echus[0] ? 'echus' : '';
  const CLIFF = [71100, 73000, -780];                         // the tallest cliff band in the HiRISE stereo terrain (map m, elevation m)
  const D0 = 150, D1 = 2.5;                                  // approach: km from the wall's foot
  const CEN = [215e3, -200e3], SUMMIT = [235.8e3, -278.2e3]; // centre of the shield, highest point in the data
  const COMP = [                                             // true-scale comparisons, metres
    { name: 'El Capitan', sub: '0.9 km of granite', h: 914, off: -11500 },
    { name: 'Grand Canyon', sub: '1.9 km, rim to river', h: 1857, off: -5000 },
    { name: 'Rupal Face, Nanga Parbat', sub: "4.6 km, Earth's tallest mountain face", h: 4600, off: 12000, left: true },
    { name: 'Mount Everest', sub: '8.85 km, sea level to summit', h: 8849, off: 6000 },
  ];
  const sst = x => { x = Math.min(Math.max(x, 0), 1); return x * x * x * (x * (6 * x - 15) + 10); };
  const lerp = (a, b, f) => a + (b - a) * f, lerp3 = (a, b, f) => a.map((v, i) => lerp(v, b[i], f));
  const ramp = (x, a, b) => Math.min(Math.max((x - a) / (b - a), 0), 1);
  const band = (x, a, b, c, d) => Math.min(ramp(x, a, b), 1 - ramp(x, c, d));   // fade in a..b, out c..d
  const gAt = d => { const [x, y] = OM.trackPos(d); return OM.ground(x, y); };

  // smoothed eye path for the run, so the camera does not judder over 40 m terrain cells at speed
  const PS = 10, PN = Math.round((D0 + 4 - 1.5) * 1000 / PS) + 1, prof = new Float32Array(PN), env = new Float32Array(PN);
  for (let i = 0; i < PN; i++) prof[i] = gAt(1.5 + i * PS / 1000);
  { const tmp = new Float32Array(PN);
    for (let i = 0; i < PN; i++) { const w = Math.max(6, Math.round((1.5 + i * PS / 1000) * 1.2)); let m = -1e9; for (let k = Math.max(0, i - w); k <= Math.min(PN - 1, i + w); k++) if (prof[k] > m) m = prof[k]; tmp[i] = m; }
    for (let pass = 0, src = tmp, dst = env; pass < 2; pass++) {
      for (let i = 0; i < PN; i++) { const w = Math.max(6, Math.round((1.5 + i * PS / 1000) * 1.2)); let s = 0, n = 0; for (let k = Math.max(0, i - w); k <= Math.min(PN - 1, i + w); k++) { s += src[k]; n++; } dst[i] = s / n; }
      if (pass === 0) { tmp.set(env); src = tmp; dst = env; }
    } }
  const eyeAt = d => { const u = (d - 1.5) * 1000 / PS, i = Math.min(Math.max(Math.floor(u), 0), PN - 2), f = u - i; return Math.max(1.7, lerp(env[i], env[i + 1], f) - gAt(d) + 1.7); };

  // --- cameras
  const camA = { d: 1100, alt: 1.3e6, look: [170e3, -160e3, 5e3], fov: 30 };
  const camB = { d: 345, alt: 3.0e5, look: [76.5e3, 96.9e3, 0], fov: 40 };
  const pitchRun = e => 3 + 10.5 * e * e;
  // lens: long while the wall is far (a wide lens shrinks every mountain), widening as it fills the frame
  const FOVK = [[150, 14], [60, 14], [20, 22], [8, 30], [2.5, 38]];
  const fovRun = d => { const x = Math.log(Math.min(Math.max(d, 2.5), 150)); for (let i = 1; i < FOVK.length; i++) { const a = Math.log(FOVK[i - 1][0]), b = Math.log(FOVK[i][0]); if (x >= b) { let t = (a - x) / (a - b); t = t * t * (3 - 2 * t); return FOVK[i - 1][1] + (FOVK[i][1] - FOVK[i - 1][1]) * t; } } return 38; };
  const startPos = OM.trackPos(D0), startAlt = gAt(D0) + eyeAt(D0);
  const lookC = OM.aim(startPos[0], startPos[1], startAlt, YAW, pitchRun(0), 150e3);
  function orbitCam(c) {
    const [mx, my] = OM.trackPos(c.d);
    return { free: true, mx, my, eye: c.alt - OM.ground(mx, my), look: c.look, fov: c.fov, yaw: YAW, pitch: 0, ruler: 0 };
  }
  function shotAt(t) { for (const k in SHOTS) if (t < SHOTS[k][1]) return [k, t - SHOTS[k][0], (t - SHOTS[k][0]) / (SHOTS[k][1] - SHOTS[k][0])]; return ['echus', 10, 1]; }
  // pacing of the run: monotone cubic through (fraction of the shot, km to go), in log distance
  const KN = [[0, 150], [4 / 52, 140], [16 / 52, 80], [29 / 52, 28], [42 / 52, 8], [1, D1]].map(([f, d]) => [f, Math.log(d)]);
  const KM = (() => {
    const n = KN.length, dl = [], m = new Array(n).fill(0);
    for (let i = 0; i < n - 1; i++) dl.push((KN[i + 1][1] - KN[i][1]) / (KN[i + 1][0] - KN[i][0]));
    for (let i = 1; i < n - 1; i++) m[i] = dl[i - 1] * dl[i] > 0 ? 2 / (1 / dl[i - 1] + 1 / dl[i]) : 0;      // zero slope at both ends
    return m;
  })();
  function runD(f) {
    f = Math.min(Math.max(f, 0), 1); let i = 0; while (i < KN.length - 2 && f > KN[i + 1][0]) i++;
    const h = KN[i + 1][0] - KN[i][0], s = (f - KN[i][0]) / h, s2 = s * s, s3 = s2 * s;
    const y = (2 * s3 - 3 * s2 + 1) * KN[i][1] + (s3 - 2 * s2 + s) * h * KM[i] + (-2 * s3 + 3 * s2) * KN[i + 1][1] + (s3 - s2) * h * KM[i + 1];
    const d = Math.exp(y); return [d, Math.log(d / D0) / Math.log(D1 / D0)];
  }
  function camAt(t) {
    const [k, , f] = shotAt(t);
    if (k === 'A') return { key: 'A', ...orbitCam(camA) };
    if (k === 'B') return { key: 'B', ...orbitCam(camB) };
    if (k === 'push') { const s = sst(f); return orbitCam({ d: lerp(camA.d, camB.d, s), alt: Math.exp(lerp(Math.log(camA.alt), Math.log(camB.alt), s)), look: lerp3(camA.look, camB.look, s), fov: lerp(camA.fov, camB.fov, s) }); }
    if (k === 'down') {
      const s = sst(f), d = lerp(camB.d, D0, s), [mx, my] = OM.trackPos(d);
      const alt = startAlt + (camB.alt - startAlt) * Math.pow(1 - s, 2.6) + (gAt(d) - gAt(D0)) * (1 - s) * 0;
      return { free: true, mx, my, eye: Math.max(alt - OM.ground(mx, my), 1.7), look: lerp3(camB.look, lookC, sst(Math.min(f * 1.25, 1))), fov: lerp(40, fovRun(D0), sst(Math.min(Math.max((f - 0.45) / 0.55, 0), 1))), yaw: YAW, pitch: 0, ruler: 0 };
    }
    if (k === 'echus') return { key: 'echus', free: false, look: null, d: ECHUS.d, eye: 1.7, yaw: YAW, pitch: ECHUS.pitch, fov: ECHUS.fov, ruler: 0 };
    if (k === 'end') {                                         // at the foot: hold, then pan to the cliff band beside the track
      const tt = t - SHOTS.end[0], p = sst((tt - 1.2) / 4.6), [cx, cy] = OM.trackPos(D1), cyaw = Math.atan2(CLIFF[0] - cx, CLIFF[1] - cy) * 180 / Math.PI;
      return { free: false, look: null, d: D1, eye: eyeAt(D1), yaw: lerp(YAW, ((cyaw + 360) % 360) - 2, p), pitch: lerp(pitchRun(1), 12.5, p), fov: lerp(fovRun(D1), 20, p), ruler: 0 };
    }
    const [d, e] = k === 'run' ? runD(f) : [D1, 1];
    return { free: false, look: null, d, eye: eyeAt(d), yaw: YAW, pitch: pitchRun(e), fov: fovRun(d), ruler: 0 };
  }

  // --- drawing helpers
  const cv = document.createElement('canvas'), ctx = cv.getContext('2d'); let W = 0, H = 0, K = 1;
  const cache = {};
  const INK = '#fff4e6', ACC = '#ffc98a', FONT = 'Inter, "Helvetica Neue", Arial, sans-serif';
  function text(s, x, y, o = {}) {
    const { size = 22, weight = 500, color = INK, align = 'left', alpha = 1, track = 0, base = 'alphabetic' } = o;
    if (alpha <= 0.003) return 0;
    ctx.save(); ctx.globalAlpha *= alpha; ctx.font = `${weight} ${size * K}px ${FONT}`; ctx.textAlign = align; ctx.textBaseline = base;
    try { ctx.letterSpacing = (track * size * K) + 'px'; } catch (e) {}
    ctx.shadowColor = 'rgba(20,10,4,.85)'; ctx.shadowBlur = 7 * K; ctx.lineJoin = 'round';
    ctx.strokeStyle = 'rgba(20,10,4,.55)'; ctx.lineWidth = 3 * K; ctx.strokeText(s, x, y);
    ctx.shadowBlur = 0; ctx.fillStyle = color; ctx.fillText(s, x, y);
    const w = ctx.measureText(s).width; ctx.restore(); return w;
  }
  function line(pts, o = {}) {
    const { color = INK, width = 2, alpha = 1, dash = null, halo = true } = o;
    if (alpha <= 0.003 || pts.length < 2) return;
    ctx.save(); ctx.globalAlpha *= alpha; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
    const path = () => { ctx.beginPath(); pts.forEach((p, i) => i ? ctx.lineTo(p[0], p[1]) : ctx.moveTo(p[0], p[1])); };
    if (halo) { ctx.strokeStyle = 'rgba(20,10,4,.5)'; ctx.lineWidth = (width + 2.5) * K; path(); ctx.stroke(); }
    if (dash) ctx.setLineDash(dash.map(v => v * K));
    ctx.strokeStyle = color; ctx.lineWidth = width * K; path(); ctx.stroke(); ctx.restore();
  }
  function dot(p, r, o = {}) { const { color = INK, alpha = 1 } = o; if (alpha <= 0.003) return; ctx.save(); ctx.globalAlpha *= alpha; ctx.fillStyle = 'rgba(20,10,4,.6)'; ctx.beginPath(); ctx.arc(p[0], p[1], (r + 1.5) * K, 0, 7); ctx.fill(); ctx.fillStyle = color; ctx.beginPath(); ctx.arc(p[0], p[1], r * K, 0, 7); ctx.fill(); ctx.restore(); }
  const P = (x, y, alt) => OM.project(x, y, alt);
  const PG = (x, y, lift = 0) => OM.project(x, y, OM.ground(x, y) + lift);
  const RIMP = (() => { const [x, y] = OM.trackPos(-T.rimDist / 1000); return [x, y]; })();
  const onTrack = (d, off = 0) => { const [x, y] = OM.trackPos(d); return [x + Nr[0] * off, y + Nr[1] * off]; };
  const km = (v, dp = 0) => v.toLocaleString('en-US', { maximumFractionDigits: dp, minimumFractionDigits: dp });

  // label with a leader line from a screen point
  function callout(p, dx, dy, lines, alpha, o = {}) {
    if (alpha <= 0.003) return;
    const q = [p[0] + dx * K, p[1] + dy * K], left = dx < 0;
    line([p, q, [q[0] + (left ? -14 : 14) * K, q[1]]], { width: 1.6, alpha });
    dot(p, 3.5, { alpha });
    lines.forEach((l, i) => text(l, q[0] + (left ? -22 : 22) * K, q[1] + (6 + i * 27) * K, { size: i ? 19 : 23, weight: i ? 400 : 600, color: i ? INK : (o.color || INK), align: left ? 'right' : 'left', alpha }));
  }

  // --- overlays per shot
  function title(al) {
    text('MARS  ·  THARSIS', 70 * K, 96 * K, { size: 20, weight: 600, color: ACC, alpha: al, track: 0.22 });
    text('Olympus Mons', 66 * K, 168 * K, { size: 74, weight: 700, alpha: al, track: -0.01 });
    text('The tallest volcano known in the solar system, and the wall around its base.', 70 * K, 214 * K, { size: 24, weight: 400, alpha: al });
    text('True scale. Measured topography, real orbital photographs, computed light. Nothing painted or generated.', 70 * K, 248 * K, { size: 19, weight: 400, color: '#e9d6c0', alpha: al * 0.95 });
  }
  function overA(tt, out) {
    title(ramp(tt, 0.4, 1.4) * out);
    const a1 = ramp(tt, 2.0, 2.8) * out, a2 = ramp(tt, 3.2, 4.0) * out, a3 = ramp(tt, 4.4, 5.2) * out;
    // width bracket, under the near edge of the shield
    const e1 = PG(CEN[0] - Nr[0] * 300e3, CEN[1] - Nr[1] * 300e3), e2 = PG(CEN[0] + Nr[0] * 300e3, CEN[1] + Nr[1] * 300e3);
    const nearP = PG(CEN[0] - U[0] * 330e3, CEN[1] - U[1] * 330e3), y = nearP[1] + 46 * K;
    line([[e1[0], y - 9 * K], [e1[0], y], [e2[0], y], [e2[0], y - 9 * K]], { width: 1.8, alpha: a1 });
    text('≈ 600 km across', (e1[0] + e2[0]) / 2, y + 30 * K, { size: 22, weight: 600, align: 'center', alpha: a1 });
    text('about the area of Arizona', (e1[0] + e2[0]) / 2, y + 56 * K, { size: 18, weight: 400, align: 'center', alpha: a1 });
    callout(PG(SUMMIT[0], SUMMIT[1]), 150, -92, ['Summit, 21.2 km above datum', '2.4 × the height of Everest above the sea'], a2);
    const foot = P(T.bx, T.by, (T.footElev + T.rimElev) / 2);
    callout(foot, -210, -6, ['The basal escarpment', 'a wall up to 8 km high'], a3, { color: ACC });
  }
  function approachLine(prog, al, labels = 1) {
    if (al <= 0.003) return;
    const pts = []; for (let d = D0; d >= D0 - (D0 - 0.4) * prog - 1e-6; d -= 1) pts.push(PG(...onTrack(d), 60));
    const vis = pts.filter(p => p[2] > 0);
    line(vis, { color: ACC, width: 2.6, alpha: al, dash: [10, 8] });
    if (prog >= 1 && vis.length > 3) {             // arrowhead at the foot
      const a = vis[vis.length - 1], b = vis[vis.length - 4], an = Math.atan2(a[1] - b[1], a[0] - b[0]);
      line([[a[0] - 15 * K * Math.cos(an - 0.45), a[1] - 15 * K * Math.sin(an - 0.45)], a, [a[0] - 15 * K * Math.cos(an + 0.45), a[1] - 15 * K * Math.sin(an + 0.45)]], { color: ACC, width: 2.6, alpha: al });
    }
    const s = PG(...onTrack(D0), 60);
    if (s[2] > 0) {
      dot(s, 6, { color: ACC, alpha: al });
      text('START', s[0] - 16 * K, s[1] + 4 * K, { size: 19, weight: 700, color: ACC, align: 'right', alpha: al * labels, track: 0.12 });
      text('150 km from the wall', s[0] - 16 * K, s[1] + 30 * K, { size: 19, weight: 400, align: 'right', alpha: al * labels });
    }
    for (const d of [100, 50]) if (D0 - (D0 - 0.4) * prog <= d) {
      const p = PG(...onTrack(d), 60), q = PG(...onTrack(d, 5000), 60);
      if (p[2] <= 0) continue;
      const n = Math.hypot(q[0] - p[0], q[1] - p[1]) || 1, ux = (q[0] - p[0]) / n, uy = (q[1] - p[1]) / n;
      line([[p[0] - ux * 7 * K, p[1] - uy * 7 * K], [p[0] + ux * 7 * K, p[1] + uy * 7 * K]], { color: ACC, width: 2.2, alpha: al });
      text(d + ' km', p[0] - Math.abs(ux) * 16 * K, p[1] - uy * 16 * K * Math.sign(ux || 1) + 7 * K, { size: 18, weight: 500, alpha: al * labels, align: 'right' });
    }
  }
  function sectionPanel(al) {
    if (al <= 0.003) return;
    const pw = 830 * K, ph = 318 * K, x0 = W - pw - 50 * K, y0 = H - ph - 56 * K;
    ctx.save(); ctx.globalAlpha = al;
    ctx.fillStyle = 'rgba(18,11,7,.74)'; ctx.strokeStyle = 'rgba(255,244,230,.22)'; ctx.lineWidth = K;
    ctx.beginPath(); ctx.roundRect(x0, y0, pw, ph, 10 * K); ctx.fill(); ctx.stroke();
    text('SECTION ALONG THE APPROACH', x0 + 22 * K, y0 + 32 * K, { size: 15, weight: 600, color: ACC, track: 0.16 });
    text('true scale, no vertical exaggeration', x0 + pw - 22 * K, y0 + 32 * K, { size: 15, weight: 400, align: 'right', color: '#e9d6c0' });
    const dA = 23, dB = -27, sx = (pw - 44 * K) / ((dA - dB) * 1000), zb = T.footElev - 700;       // px per metre
    const X = d => x0 + 22 * K + (dA - d) * 1000 * sx, Y = z => y0 + ph - 46 * K - (z - zb) * sx;
    ctx.beginPath(); ctx.moveTo(X(dA), Y(zb));
    for (let d = dA; d >= dB - 1e-6; d -= 0.1) ctx.lineTo(X(d), Y(gAt(d)));
    ctx.lineTo(X(dB), Y(zb)); ctx.closePath(); ctx.fillStyle = '#b98556'; ctx.fill();
    ctx.restore(); ctx.save(); ctx.globalAlpha = al;
    const zf = T.footElev, zr = T.rimElev, dr = -T.rimDist / 1000;
    line([[X(0), Y(zf)], [X(dr - 3), Y(zf)]], { width: 1, dash: [4, 4], halo: false, color: 'rgba(255,244,230,.6)' });
    line([[X(dr) - 5 * K, Y(zr)], [X(dr - 3) + 5 * K, Y(zr)]], { width: 1.4, halo: false });
    line([[X(dr - 3) - 5 * K, Y(zf)], [X(dr - 3) + 5 * K, Y(zf)]], { width: 1.4, halo: false });
    line([[X(dr - 3), Y(zf)], [X(dr - 3), Y(zr)]], { width: 1.6, halo: false });
    text(km((zr - zf) / 1000, 2) + ' km', X(dr - 3) + 12 * K, (Y(zf) + Y(zr)) / 2 + 4 * K, { size: 21, weight: 700, color: ACC });
    text('foot to rim', X(dr - 3) + 12 * K, (Y(zf) + Y(zr)) / 2 + 25 * K, { size: 14, weight: 400 });
    const yb = Y(zb) + 14 * K;
    line([[X(0), yb - 5 * K], [X(0), yb], [X(dr), yb], [X(dr), yb - 5 * K]], { width: 1.2, halo: false });
    text(km(T.rimDist / 1000, 0) + ' km  ·  mean slope 22°  ·  cliff bands to 67°', (X(0) + X(dr)) / 2, yb + 20 * K, { size: 14, weight: 500, align: 'center' });
    // Earth, at the same scale, standing on the plain
    COMP.forEach((c, i) => {
      const d = [20.2, 15.2, 9.6, 4.6][i], xb = X(d), g = gAt(d);
      ctx.fillStyle = 'rgba(255,244,230,.9)'; ctx.fillRect(xb - 3 * K, Y(g + c.h), 6 * K, Y(g) - Y(g + c.h));
      text(c.name.split(',')[0], xb, Y(g + c.h) - 27 * K, { size: 14, weight: 600, align: 'center' });
      text(km(c.h / 1000, c.h < 3000 ? 1 : 2) + ' km', xb, Y(g + c.h) - 9 * K, { size: 13.5, weight: 400, color: '#e9d6c0', align: 'center' });
    });
    ctx.restore();
  }
  function overB(tt, out, lineOut) {
    approachLine(sst(ramp(tt, 0.6, 2.6)), ramp(tt, 0.4, 1.0) * lineOut, out);
    const a1 = ramp(tt, 3.0, 3.8) * out, a2 = ramp(tt, 4.6, 5.6) * out, a0 = ramp(tt, 0.3, 1.1) * out;
    text('THE APPROACH', 70 * K, 96 * K, { size: 20, weight: 600, color: ACC, alpha: a0, track: 0.22 });
    text('Northern escarpment, 23°N 224°E', 68 * K, 142 * K, { size: 40, weight: 700, alpha: a0 });
    text('We land on the plain 150 km out and travel south, straight at the wall.', 70 * K, 180 * K, { size: 22, weight: 400, alpha: a0 });
    const f = P(T.bx, T.by, T.footElev), r = P(T.bx, T.by, T.footElev + (T.rimElev - T.footElev));
    const rim = PG(...onTrack(-T.rimDist / 1000));
    callout(rim, 120, -110, ['Rim of the escarpment', km((T.rimElev - T.footElev) / 1000, 2) + ' km above its foot'], a1, { color: ACC });
    callout(PG(SUMMIT[0], SUMMIT[1]), 330, -24, ['Summit', '370 km beyond the rim'], a1 * 0.95);
    sectionPanel(a2);
  }
  function hudAlt(alt, al) {
    text('ALTITUDE', 70 * K, H - 118 * K, { size: 17, weight: 600, color: ACC, alpha: al, track: 0.2 });
    text(alt >= 1000 ? km(alt / 1000, alt < 10000 ? 1 : 0) + ' km' : km(alt, 0) + ' m', 68 * K, H - 62 * K, { size: 54, weight: 700, alpha: al });
  }
  function ruler(d, al, NK = 8) {
    if (al <= 0.003) return;
    const [rx, ry] = RIMP, base = P(rx, ry, T.footElev), top = P(rx, ry, T.footElev + 8000), pxkm = Math.abs(base[1] - top[1]) / 8;
    for (let k = 0; k < NK; k++) {
      const a = P(rx, ry, T.footElev + k * 1000), b = P(rx, ry, T.footElev + (k + 1) * 1000);
      line([a, b], { color: k % 2 ? '#e2553a' : '#fffaf2', width: Math.max(3, Math.min(7, pxkm * 0.16 / K)), alpha: al, halo: k === 0 });
    }
    for (let k = 0; k <= NK; k++) {
      if (pxkm < 30 * K && k % 2) continue; if (pxkm < 15 * K && k % 4) continue;
      const a = P(rx, ry, T.footElev + k * 1000);
      line([[a[0] + 4 * K, a[1]], [a[0] + 12 * K, a[1]]], { width: 1.6, alpha: al });
      text(k + ' km', a[0] + 18 * K, a[1] + 6 * K, { size: 18, weight: 600, alpha: al });
    }
    const rimY = P(rx, ry, T.rimElev);
    line([[rimY[0] - 6 * K, rimY[1]], [rimY[0] - 30 * K, rimY[1]]], { width: 1.6, alpha: al, color: ACC });
    text('rim, ' + km((T.rimElev - T.footElev) / 1000, 2) + ' km', rimY[0] - 36 * K, rimY[1] + 6 * K, { size: 19, weight: 700, color: ACC, alpha: al, align: 'right' });
    text('above the foot of the wall', rimY[0] - 36 * K, rimY[1] + 29 * K, { size: 15, weight: 400, alpha: al, align: 'right' });
  }
  function comparisons(al) {
    if (al <= 0.003) return;
    COMP.forEach(c => {
      const x = RIMP[0] + Nr[0] * c.off, y = RIMP[1] + Nr[1] * c.off, left = c.left !== undefined ? c.left : c.off < 0, sg = left ? -1 : 1;
      const a = P(x, y, T.footElev), b = P(x, y, T.footElev + c.h);
      if (a[2] <= 0) return;
      line([a, b], { width: 5, alpha: al, color: '#fffaf2' });
      line([[b[0] - 9 * K, b[1]], [b[0] + 9 * K, b[1]]], { width: 2.2, alpha: al });
      text(c.name, b[0] + sg * 16 * K, b[1] + 3 * K, { size: 20, weight: 600, alpha: al, align: left ? 'right' : 'left' });
      text(c.sub, b[0] + sg * 16 * K, b[1] + 27 * K, { size: 16, weight: 400, alpha: al, color: '#f1e2d0', align: left ? 'right' : 'left' });
    });
  }
  function hudRun(d, sk, al) {
    text("DISTANCE TO THE WALL'S FOOT", 70 * K, H - 150 * K, { size: 16, weight: 600, color: ACC, alpha: al, track: 0.2 });
    const w = text(km(d, d < 20 ? 1 : 0), 68 * K, H - 86 * K, { size: 64, weight: 700, alpha: al });
    text('km', 68 * K + w + 12 * K, H - 86 * K, { size: 30, weight: 500, alpha: al });
    text('Skyline ' + sk.ang.toFixed(1) + '° above level, ' + km((sk.h - T.footElev) / 1000, 1) + ' km above the foot of the wall', 70 * K, H - 52 * K, { size: 19, weight: 400, alpha: al });
  }
  function caption(lines, al) { lines.forEach((l, i) => text(l, W / 2, 96 * K + i * 36 * K, { size: i ? 23 : 27, weight: i ? 400 : 600, align: 'center', alpha: al })); }
  // kilometre rungs up the wall: the real ground points on the line ahead where the climb passes each km
  const RUNGS = (() => {
    const out = [{ k: 0, d: 0 }]; let k = 1;
    for (let d = 0; d > -T.rimDist / 1000 - 1 && k < 8; d -= 0.02) if (gAt(d) >= T.footElev + k * 1000) { out.push({ k, d }); k++; }
    out.push({ k: (T.rimElev - T.footElev) / 1000, d: -T.rimDist / 1000, rim: true });
    return out.map(r => { const [x, y] = OM.trackPos(r.d); return { ...r, x, y, z: OM.ground(x, y) }; });
  })();
  function ladder(al) {
    if (al <= 0.003) return;
    const pts = RUNGS.map(r => ({ r, p: P(r.x, r.y, r.z + 4), vis: OM.visible(r.x, r.y, r.z + 12) })).filter(o => o.vis && o.p[2] > 0);
    line(pts.map(o => o.p), { width: 1.6, alpha: al * 0.9, dash: [3, 7] });
    let lastY = -1e9; const labelled = new Set();               // label from the top down, skipping rungs that crowd
    for (let i = pts.length - 1; i >= 0; i--) if (Math.abs(pts[i].p[1] - lastY) >= 26 * K) { labelled.add(pts[i]); lastY = pts[i].p[1]; }
    pts.forEach(o => {
      const { r, p } = o;
      line([[p[0] - 26 * K, p[1]], [p[0] + 26 * K, p[1]]], { width: r.rim ? 3 : 2.4, alpha: al, color: r.rim ? ACC : INK });
      if (labelled.has(o)) text(r.rim ? 'rim, ' + km(r.k, 2) + ' km' : r.k ? '+' + r.k + ' km' : 'foot of the wall', p[0] + 38 * K, p[1] + 7 * K, { size: r.rim || !r.k ? 20 : 21, weight: 600, alpha: al, color: r.rim ? ACC : INK });
    });
  }
  function overRun(d, f, sk) {
    hudRun(d, sk, ramp(f, 0.0, 0.03));
    caption(['150 km out. The rim is already above the horizon, but 150 km of dusty air hides it.', 'Eye level, 2 m above the plain, through a long lens. Morning in northern summer, on a clear day.'], band(-d, -151, -150.5, -134, -128) * ramp(f, 0.005, 0.04));
    caption(['The wall surfaces through the haze.', 'Still 100 km away.'], band(-d, -124, -119, -105, -101));
    caption(['The summit is 370 km beyond that rim and 14 km higher.', 'From this plain it never comes into view.'], band(-d, -98, -94, -82, -78));
    ruler(d, band(-d, -76, -70, -27, -23));
    comparisons(band(-d, -67, -61, -32, -27));
    caption(['Earth, at true scale, standing at the distance of the rim'], band(-d, -65, -60, -34, -29));
    caption(['Not a sheer cliff: a mountain front 8 km high.', 'Mean slope 22°. Its real cliffs are bands a few hundred metres high.'], band(-d, -22, -20, -18.2, -17.4));
    caption(['Ahead, the foot of the wall was mapped in stereo by HiRISE.', 'From here on the ground is measured at 1 m.'], band(-d, -17, -16.2, -12.4, -11.4));
    ladder(ramp(-d, -11, -9.5));
    caption(['Each rung is one kilometre of climb.', 'El Capitan would fit between any two of them.'], band(-d, -9.3, -8.3, -4.2, -3.6));
  }
  function overEnd(tt) {
    const al = band(tt, 0.4, 1.2, 4.2, 5.0);
    ctx.save(); ctx.globalAlpha = al * 0.55; const g = ctx.createLinearGradient(0, H * 0.45, 0, H); g.addColorStop(0, 'rgba(15,9,5,0)'); g.addColorStop(1, 'rgba(15,9,5,1)'); ctx.fillStyle = g; ctx.fillRect(0, H * 0.45, W, H * 0.55); ctx.restore();
    text('OLYMPUS MONS  ·  NORTHERN ESCARPMENT', 70 * K, H - 250 * K, { size: 18, weight: 600, color: ACC, alpha: al, track: 0.2 });
    text('8.4 km from foot to rim, in 20 km.', 68 * K, H - 196 * K, { size: 46, weight: 700, alpha: al });
    text("Earth's tallest mountain face, the Rupal Face of Nanga Parbat, is 4.6 km.", 70 * K, H - 156 * K, { size: 23, weight: 400, alpha: al });
    const a3 = band(tt, 6.0, 6.8, 10.2, 10.8);
    if (a3 > 0.003) callout(P(CLIFF[0], CLIFF[1], CLIFF[2] + 60), -420, 150, ['A real cliff: 230 m high, 67° steep', 'the tallest sheer face in the HiRISE stereo terrain here'], a3);
  }
  function credits(a2) {
    text('Topography: MOLA (NASA/GSFC), HRSC and MOLA blended model and CTX stereo models (USGS Astrogeology, ESA/DLR/FU Berlin, NASA/JPL/MSSS).', 70 * K, H - 100 * K, { size: 16, weight: 400, alpha: a2, color: '#e9d6c0' });
    text('Surface colour and fine relief: Viking Orbiter, CTX and HiRISE photographs, calibrated to Mars Express HRSC. Sky: dust-scattering model, optical depth 0.25. Stones and soil grain are modelled.', 70 * K, H - 76 * K, { size: 16, weight: 400, alpha: a2, color: '#e9d6c0' });
    text('Rendered entirely in code, at true scale. No generated imagery.', 70 * K, H - 52 * K, { size: 16, weight: 600, alpha: a2 });
  }

  function overEchus(tt) {
    const al = ramp(tt, 0.7, 1.6);
    ctx.save(); ctx.globalAlpha = 0.55; const g = ctx.createLinearGradient(0, H * 0.5, 0, H); g.addColorStop(0, 'rgba(15,9,5,0)'); g.addColorStop(1, 'rgba(15,9,5,1)'); ctx.fillStyle = g; ctx.fillRect(0, H * 0.5, W, H * 0.5); ctx.restore();
    text('FOR COMPARISON  ·  ' + ECHUS.lines[0].toUpperCase(), 70 * K, 96 * K, { size: 18, weight: 600, color: ACC, alpha: al, track: 0.2 });
    if (ECHUS.lines[1]) text(ECHUS.lines[1], 68 * K, 142 * K, { size: 40, weight: 700, alpha: al });
    if (ECHUS.lines[2]) text(ECHUS.lines[2], 70 * K, 180 * K, { size: 22, weight: 400, alpha: al });
    ruler(ECHUS.d, band(tt, 1.6, 2.4, 6.0, 6.8), ECHUS.rulerKm);
    credits(ramp(tt, 5.6, 6.8));
  }

  async function frame(t, o = {}) {
    const { w = 1920, h = 1080, fps = 24, samples = 1, staticSamples = 4, quality = 'still', overlays = true, type = 'image/jpeg' } = o;
    if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; } W = w; H = h; K = h / 1080;
    const c = camAt(t), { key, ...st } = c, [k, tt, f] = shotAt(t);
    // metres travelled during a half-frame exposure: fine ground detail and stones blur away at speed
    let blur = 0;
    if (!key) { const a = camAt(Math.max(t - 0.25 / fps, 0)), b = camAt(Math.min(t + 0.25 / fps, DUR)), pa = a.free ? [a.mx, a.my] : OM.trackPos(a.d), pb = b.free ? [b.mx, b.my] : OM.trackPos(b.d); blur = Math.hypot(pa[0] - pb[0], pa[1] - pb[1]); }
    const set = { w, h, quality, lt: LT, ls: LS, tau: TAU, photo: 1, detail: 1, blur, seed: (t * 7.31) % 1, grain: 2.2, ...st };
    if (key && cache[key]) { Object.assign(OM.state, st); await OM.still({ ...set, samples: 0 }); ctx.drawImage(cache[key], 0, 0); }
    else {
      await OM.still({ ...set, samples: key ? staticSamples : samples });
      ctx.drawImage(document.getElementById('gl'), 0, 0);
      if (key) cache[key] = await createImageBitmap(cv);
    }
    if (overlays) {
      ctx.save();
      if (k === 'A') overA(tt, 1);
      else if (k === 'push') { overA(8, 1 - ramp(f, 0, 0.22)); }
      else if (k === 'B') overB(tt, 1, 1);
      else if (k === 'down') { overB(20, 1 - ramp(f, 0, 0.1), 1 - ramp(f, 0.62, 0.86)); hudAlt(OM.camInfo().alt - gAt(D0), band(f, 0.06, 0.16, 0.93, 1.0)); }
      else if (k === 'run') { const [d] = runD(f); overRun(d, f, OM.skylineAt()); }
      else if (k === 'end') { hudRun(D1, OM.skylineAt(), 1 - ramp(tt, 0.2, 1.2)); ladder(1 - ramp(tt, 0.4, 1.6)); overEnd(tt); }
      else overEchus(tt);
      // fade from and to black, and dip to black between the two places
      const cut = SHOTS.echus[0], fb = Math.max(1 - ramp(t, 0, 1.2), ramp(t, DUR - 1.2, DUR), 1 - Math.min(Math.abs(t - cut) / 0.6, 1));
      if (fb > 0) { ctx.globalAlpha = fb; ctx.fillStyle = '#000'; ctx.fillRect(0, 0, W, H); }
      ctx.restore();
    }
    return cv.toDataURL(type, 0.96);
  }
  return { frame, DUR, SHOTS, camAt, siteAt, SITE };
})();
