import { VERT, FRAG, BLIT } from './shader.js';
import { buildAtmoLUT } from './atmo.js';

const $ = id => document.getElementById(id);
const D2R = Math.PI / 180;
const canvas = $('gl');
const gl = canvas.getContext('webgl2', { antialias: false, alpha: false, powerPreference: 'high-performance', preserveDrawingBuffer: true });

// ------------------------------------------------------------------ dust optics (see README)
const DUST = {
  om: [0.955, 0.865, 0.745],         // single-scattering albedo at ~610 / 550 / 465 nm
  g1: [0.55, 0.62, 0.68], g2: 0.92, gf: 0.25,   // two-lobe Henyey-Greenstein, mean g 0.64 / 0.70 / 0.74
  tauR: [0.0022, 0.0033, 0.0065], // CO2 Rayleigh optical depth at ~7 mbar
  H: 11000,                       // scale height, m
};

const state = {
  d: 20, eye: 1.7, yaw: 0, pitch: 5.5, fov: 22, lt: 9, ls: 90, tau: 0.25,
  detail: 1, mode: 0, vex: 1, ev: 0, ruler: 0, free: false, mx: 0, my: 0, look: null, photo: 1, fine: 1, blur: 0, seed: 0, grain: 1.6,
};
// ?site=name loads the terrain in data-name/ instead of data/ (same file layout)
const SITE = (new URLSearchParams(location.search).get('site') || '').replace(/[^a-z0-9-]/g, ''), DATA = SITE ? `data-${SITE}/` : 'data/';
const LUNIT = [0, 1, 2, 5, 10, 11], PUNIT = [7, 8, 9, 12, 13];   // texture units of the terrain levels and photo layers
let meta, levels = [], photos = [], detail = null, R = 3394000, prog, blit, quad, accum = null, lut = null, lutKey = '';
let frameN = 0, lastInput = 0, moveScale = 0.5, raf = 0, playing = null, cam = null;

// ------------------------------------------------------------------ terrain on the CPU (camera placement, readouts)
function levelH(L, x, y) {
  let u = (x - L.x0) / L.cell, v = (y - L.y0) / L.cell;
  u = Math.min(Math.max(u, 0), L.n - 1.001); v = Math.min(Math.max(v, 0), L.n - 1.001);
  const i = Math.floor(u), j = Math.floor(v), fx = u - i, fy = v - j, n = L.n, rg = L.rg;
  const q = k => rg[2 * k] * 256 + rg[2 * k + 1];
  const a = q(j * n + i), b = q(j * n + i + 1), c = q((j + 1) * n + i), d = q((j + 1) * n + i + 1);
  return L.hmin + ((a + (b - a) * fx) * (1 - fy) + (c + (d - c) * fx) * fy) * L.hstep;
}
function inside(L, x, y) {
  const s = L.cell * (L.n - 1), u = (x - L.x0) / s, v = (y - L.y0) / s;
  const t = Math.min(Math.max(Math.min(u, 1 - u, v, 1 - v) / 0.04, 0), 1);
  return t * t * (3 - 2 * t);
}
function detailH(x, y) {                 // the repeating sample of fine relief (see shader)
  const D = detail, n = D.n, u = x / D.cell, v = y / D.cell, fu = Math.floor(u), fv = Math.floor(v), fx = u - fu, fy = v - fv;
  const i = ((fu % n) + n) % n, j = ((fv % n) + n) % n, i1 = (i + 1) % n, j1 = (j + 1) % n;
  const q = k => D.rg[2 * k] * 256 + D.rg[2 * k + 1];
  const p = q(j * n + i), b = q(j * n + i1), c = q(j1 * n + i), d = q(j1 * n + i1);
  return D.hmin + ((p + (b - p) * fx) * (1 - fy) + (c + (d - c) * fx) * fy) * D.hstep;
}
function ground(x, y) {
  let wA = 0, wB = 0;
  if (state.fine && levels[4]) {
    wA = inside(levels[4], x, y); if (wA >= 1) return levelH(levels[4], x, y) * state.vex;
    wB = inside(levels[5], x, y); if (wB >= 1) return levelH(levels[5], x, y) * state.vex;
  }
  let h = groundBase(x, y);
  if (state.detail && detail) {
    const t = Math.min(Math.max((h + 700) / -500, 0), 1), wd = (1 - Math.max(wA, wB)) * t * t * (3 - 2 * t);
    if (wd > 0) h += wd * detailH(x, y);
  }
  if (wA > 0) h += (levelH(levels[4], x, y) - h) * wA;
  if (wB > 0) h += (levelH(levels[5], x, y) - h) * wB;
  return h * state.vex;
}
function groundBase(x, y) {
  const [L0, L1, L2, LG] = levels, w2 = inside(L2, x, y);
  if (w2 >= 1) return levelH(L2, x, y);
  const w1 = inside(L1, x, y);
  let h;
  if (w1 >= 1) h = levelH(L1, x, y);
  else {
    const w0 = inside(L0, x, y);
    h = w0 >= 1 ? levelH(L0, x, y) : levelH(LG, x, y);
    if (w0 > 0 && w0 < 1) h += (levelH(L0, x, y) - h) * w0;
  }
  if (w1 > 0 && w1 < 1) h += (levelH(L1, x, y) - h) * w1;
  if (w2 > 0) h += (levelH(L2, x, y) - h) * w2;
  return h;
}

// ------------------------------------------------------------------ geometry
function worldFromMap(mx, my, alt) {
  const s = Math.hypot(mx, my), th = s / R, rr = R + alt, k = s > 1e-6 ? Math.sin(th) / s : 1 / R;
  return [rr * k * mx, rr * k * my, rr * Math.cos(th) - R];
}
function localFrame(p) {
  const v = [p[0], p[1], p[2] + R], r = Math.hypot(...v), up = v.map(c => c / r), s = Math.hypot(v[0], v[1]);
  const d = s > 1 ? [v[0] / s, v[1] / s] : [1, 0];
  const er = [up[2] * d[0], up[2] * d[1], -s / r], ep = [-d[1], d[0], 0];
  return {
    ex: [0, 1, 2].map(i => d[0] * er[i] - d[1] * ep[i]),
    ey: [0, 1, 2].map(i => d[1] * er[i] + d[0] * ep[i]), up,
  };
}
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const norm = a => { const l = Math.hypot(...a); return a.map(c => c / l); };

// Sun direction at the site from season (Ls) and local true solar time
function sunVector() {
  const ls = state.ls * D2R, lat = meta.lat0 * D2R;
  const dec = Math.asin(0.42565 * Math.sin(ls)) + 0.25 * D2R * Math.sin(ls);
  const H = (state.lt - 12) * 15 * D2R;
  const el = Math.asin(Math.sin(lat) * Math.sin(dec) + Math.cos(lat) * Math.cos(dec) * Math.cos(H));
  const az = Math.atan2(-Math.sin(H) * Math.cos(dec), Math.sin(dec) * Math.cos(lat) - Math.cos(dec) * Math.sin(lat) * Math.cos(H));
  return { v: [Math.sin(az) * Math.cos(el), Math.cos(az) * Math.cos(el), Math.sin(el)], el: el / D2R, az: ((az / D2R) + 360) % 360 };
}
function chap(mu, z) {
  const X = (R + meta.zref) / DUST.H, c = Math.sqrt(0.5 * Math.PI * X);
  if (mu >= 0) return c / ((c - 1) * mu + 1);
  const s = Math.sqrt(Math.max(1 - mu * mu, 0));
  return Math.min(2 * c * Math.exp(Math.min(X * (1 - s), 30)) * Math.sqrt(s) - c / ((c - 1) * (-mu) + 1), 1e4);
}

function trackPos(d) {
  const t = meta.track, a = t.az * D2R;
  return [t.bx - d * 1000 * Math.sin(a), t.by - d * 1000 * Math.cos(a)];
}
function updateCamera() {
  if (!state.free) { [state.mx, state.my] = trackPos(state.d); }
  const g = ground(state.mx, state.my), alt = g + state.eye;
  const p = worldFromMap(state.mx, state.my, alt), F = localFrame(p);
  const y = state.yaw * D2R, pt = state.pitch * D2R;
  let fwd = [0, 1, 2].map(i => Math.cos(pt) * (Math.sin(y) * F.ex[i] + Math.cos(y) * F.ey[i]) + Math.sin(pt) * F.up[i]);
  let right = [0, 1, 2].map(i => Math.cos(y) * F.ex[i] - Math.sin(y) * F.ey[i]);
  if (state.look) {                       // aim at a map point [x, y, altitude] instead (used by the film script)
    const L = worldFromMap(...state.look); fwd = norm([0, 1, 2].map(i => L[i] - p[i])); right = norm(cross(fwd, F.up));
  }
  cam = { p, fwd, right, upv: cross(right, fwd), up: F.up, ground: g, alt };
}

// Highest terrain along the view azimuth, as seen from the camera on a spherical planet
function skyline() {
  const y = state.yaw * D2R, sx = Math.sin(y), sy = Math.cos(y), rc = R + cam.alt;
  let best = { ang: -90, s: 0, h: 0 };
  for (let s = 60; s < 5.2e5; s += Math.max(40, s * 0.004)) {
    const h = ground(state.mx + sx * s, state.my + sy * s), rt = R + h, psi = s / R;
    const ang = Math.atan2(rt * Math.cos(psi) - rc, rt * Math.sin(psi)) / D2R;
    if (ang > best.ang) best = { ang, s, h };
  }
  return best;
}

// ------------------------------------------------------------------ GL setup
function compile(type, src) {
  const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s);
  if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
  return s;
}
function program(vs, fs) {
  const p = gl.createProgram();
  gl.attachShader(p, compile(gl.VERTEX_SHADER, vs)); gl.attachShader(p, compile(gl.FRAGMENT_SHADER, fs));
  gl.bindAttribLocation(p, 0, 'aPos'); gl.linkProgram(p);
  if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
  const u = {}, n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS);
  for (let i = 0; i < n; i++) { const a = gl.getActiveUniform(p, i); u[a.name] = gl.getUniformLocation(p, a.name); }
  return { p, u };
}
async function loadLevel(L, unit) {
  const blob = await (await fetch(DATA + L.file)).blob();
  const bmp = await createImageBitmap(blob, { premultiplyAlpha: 'none', colorSpaceConversion: 'none' });
  const c = document.createElement('canvas'); c.width = c.height = L.n;
  const ctx = c.getContext('2d', { willReadFrequently: true }); ctx.drawImage(bmp, 0, 0);
  const d = ctx.getImageData(0, 0, L.n, L.n).data, rg = new Uint8Array(L.n * L.n * 2);
  for (let i = 0, k = 0; i < d.length; i += 4, k += 2) { rg[k] = d[i]; rg[k + 1] = d[i + 1]; }
  c.width = c.height = 1;
  const tex = gl.createTexture();
  gl.activeTexture(gl.TEXTURE0 + unit); gl.bindTexture(gl.TEXTURE_2D, tex);
  gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RG8, L.n, L.n, 0, gl.RG, gl.UNSIGNED_BYTE, rg);
  for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.NEAREST], [gl.TEXTURE_MAG_FILTER, gl.NEAREST], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
  return { ...L, rg, tex };
}
// photo textures (JPEG, values = reflectance ratio / 2)
async function loadPhoto(P, unit) {
  const blob = await (await fetch(DATA + P.file)).blob();
  let bmp = await createImageBitmap(blob, { premultiplyAlpha: 'none', colorSpaceConversion: 'none' });
  const max = gl.getParameter(gl.MAX_TEXTURE_SIZE);
  if (bmp.width > max) bmp = await createImageBitmap(bmp, { resizeWidth: max, resizeHeight: max, resizeQuality: 'high' });
  const tex = gl.createTexture();
  gl.activeTexture(gl.TEXTURE0 + unit); gl.bindTexture(gl.TEXTURE_2D, tex);
  if (P.gray) gl.texImage2D(gl.TEXTURE_2D, 0, gl.R8, gl.RED, gl.UNSIGNED_BYTE, bmp);
  else gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB8, gl.RGB, gl.UNSIGNED_BYTE, bmp);
  bmp.close();
  gl.generateMipmap(gl.TEXTURE_2D);
  for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
  return { ...P, tex };
}
function floatTex(unit, w, h, data, old) {
  const tex = old || gl.createTexture();
  gl.activeTexture(gl.TEXTURE0 + unit); gl.bindTexture(gl.TEXTURE_2D, tex);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA16F, w, h, 0, gl.RGBA, gl.FLOAT, data);
  for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
  return tex;
}
function ensureAccum(w, h) {
  if (accum && accum.w === w && accum.h === h) return;
  if (accum) { gl.deleteTexture(accum.tex); gl.deleteFramebuffer(accum.fbo); }
  const tex = gl.createTexture();
  gl.activeTexture(gl.TEXTURE0 + 6); gl.bindTexture(gl.TEXTURE_2D, tex);
  gl.texImage2D(gl.TEXTURE_2D, 0, accum16 ? gl.RGBA16F : gl.RGBA8, w, h, 0, gl.RGBA, accum16 ? gl.HALF_FLOAT : gl.UNSIGNED_BYTE, null);
  for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
  const fbo = gl.createFramebuffer(); gl.bindFramebuffer(gl.FRAMEBUFFER, fbo);
  gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, tex, 0);
  accum = { tex, fbo, w, h }; frameN = 0;
}
let accum16 = false;

// ------------------------------------------------------------------ atmosphere LUT + exposure
function updateAtmosphere(sun) {
  const mu0 = dot(cam.up, sun.v), air = chap(mu0);
  const key = [state.tau, mu0.toFixed(4)].join();
  if (key !== lutKey) {
    lut = buildAtmoLUT({ tau: state.tau, om: DUST.om, g1: DUST.g1, g2: DUST.g2, gf: DUST.gf, mu0, air, alb: meta.albedo });
    lut.tJ = floatTex(3, lut.NMU, lut.NT, lut.jms, lut_tJ); lut_tJ = lut.tJ;
    lut.tE = floatTex(4, 1, lut.NT, lut.ed, lut_tE); lut_tE = lut.tE;
    lutKey = key;
  }
  // exposure: keep sunlit ground (or, at low Sun, a slope turned toward it) at a fixed mid-tone, like an adapted eye
  const u = Math.min(Math.exp(-(cam.alt - meta.zref) / DUST.H), 1), k = u * (lut.NT - 1), k0 = Math.min(Math.floor(k), lut.NT - 2), f = k - k0;
  let Y = 0; const wY = [0.2126, 0.7152, 0.0722];
  for (let c = 0; c < 3; c++) {
    const Ed = lut.ed[k0 * 4 + c] * (1 - f) + lut.ed[(k0 + 1) * 4 + c] * f;
    const Ts = Math.exp(-(state.tau + DUST.tauR[c]) * u * air);
    Y += wY[c] * meta.albedo[c] / Math.PI * (Math.PI * Ts * Math.max(mu0, 0.42) + Ed);
  }
  return 0.30 / Math.max(Y, 1e-5) * Math.pow(2, state.ev);
}
let lut_tJ = null, lut_tE = null;

// ------------------------------------------------------------------ drawing
const QUALITY = { move: { rel: 0.008, steps: 700, na: 10, sh: 40, blur: 1 }, still: { rel: 0.004, steps: 1400, na: 16, sh: 72 }, best: { rel: 0.002, steps: 2800, na: 28, sh: 110 } };
function halton(i, b) { let f = 1, r = 0; while (i > 0) { f /= b; r += f * (i % b); i = Math.floor(i / b); } return r; }

function drawScene(w, h, q, n, strip) {
  const sun = sunVector(), expo = updateAtmosphere(sun), u = prog.u;
  gl.useProgram(prog.p);
  gl.bindFramebuffer(gl.FRAMEBUFFER, accum.fbo); gl.viewport(0, 0, w, h);
  if (strip) { gl.enable(gl.SCISSOR_TEST); gl.scissor(0, strip[0], w, strip[1]); } else gl.disable(gl.SCISSOR_TEST);
  if (n > 0) { gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA); } else gl.disable(gl.BLEND);
  const tanF = Math.tan(state.fov * D2R / 2);
  gl.uniform2f(u.uRes, w, h);
  gl.uniform2f(u.uJit, n ? halton(n, 2) - 0.5 : 0, n ? halton(n, 3) - 0.5 : 0);
  gl.uniform3fv(u.uCam, cam.p); gl.uniform3fv(u.uRight, cam.right); gl.uniform3fv(u.uUpV, cam.upv); gl.uniform3fv(u.uFwd, cam.fwd);
  gl.uniform1f(u.uTanF, tanF); gl.uniform1f(u.uPix, 2 * tanF / h);
  gl.uniform1f(u.uR, R); gl.uniform1f(u.uHmaxT, meta.hmax * state.vex + 50);
  levels.forEach((L, i) => {
    gl.uniform1i(u['uH' + i], LUNIT[i]);
    gl.uniform4f(u['uL' + i], L.x0, L.y0, L.cell, L.n); gl.uniform2f(u['uE' + i], L.hmin, L.hstep);
  });
  gl.uniform3fv(u.uSun, sun.v);
  gl.uniform1f(u.uTau, state.tau); gl.uniform1f(u.uHd, DUST.H); gl.uniform1f(u.uZref, meta.zref);
  gl.uniform3fv(u.uTauR, DUST.tauR); gl.uniform3fv(u.uOm, DUST.om); gl.uniform3fv(u.uG1, DUST.g1);
  gl.uniform1f(u.uG2, DUST.g2); gl.uniform1f(u.uGf, DUST.gf);
  gl.uniform1i(u.uJms, 3); gl.uniform1i(u.uEd, 4);
  gl.uniform3fv(u.uAlb, meta.albedo); gl.uniform1f(u.uExpo, expo);
  gl.uniform1f(u.uStepRel, q.rel); gl.uniform1i(u.uMaxSteps, q.steps); gl.uniform1i(u.uNA, q.na); gl.uniform1i(u.uShSteps, q.sh);
  gl.uniform1f(u.uDetail, state.detail); gl.uniform1f(u.uAlpha, 1 / (n + 1)); gl.uniform1f(u.uVex, state.vex);
  gl.uniform1i(u.uMode, state.mode); gl.uniform1f(u.uBlur, Math.max(state.blur, q.blur || 0));   // while the view is moving, stones and fine grain are skipped
  gl.uniform1f(u.uSeed, (state.seed + n * 0.618) % 1); gl.uniform1f(u.uGrain, state.grain);
  gl.uniform1f(u.uFine, state.fine && levels[4] ? 1 : 0);
  if (detail) { gl.uniform1i(u.uHD, 14); gl.uniform4f(u.uLD, 0, 0, detail.cell, detail.n); gl.uniform2f(u.uED, detail.hmin, detail.hstep); }
  ['CG', 'C0', 'C2', 'C3', 'C4'].forEach((k, i) => {
    const P = photos[i]; gl.uniform1i(u['u' + k], PUNIT[i]);
    // the 232 m Viking tone is mostly relief shading, useful from the air; near the ground it fades back
    const near = i === 1 ? 0.3 + 0.7 * Math.min(Math.max((cam.alt - cam.ground - 2000) / 60000, 0), 1) : 1;
    gl.uniform4f(u['u' + k + 'b'], P ? P.x0 : 0, P ? P.y0 : 0, P ? P.size : 1, P && state.photo && state.mode !== 1 ? P.strength * near : 0);
  });
  if (state.ruler) {
    const t = meta.track, base = ground(t.bx, t.by), pb = worldFromMap(t.bx, t.by, base), F = localFrame(pb);
    const dist = Math.hypot(pb[0] - cam.p[0], pb[1] - cam.p[1], pb[2] - cam.p[2]);
    gl.uniform3fv(u.uRulP, pb); gl.uniform3fv(u.uRulA, F.up);
    gl.uniform2f(u.uRulS, 8000 * state.vex, Math.max(30, 1.4 * (2 * tanF / h) * dist));
  } else gl.uniform2f(u.uRulS, 0, 0);
  gl.drawArrays(gl.TRIANGLES, 0, 3);
  gl.disable(gl.SCISSOR_TEST); gl.disable(gl.BLEND);
  return sun;
}
function present() {
  gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.viewport(0, 0, canvas.width, canvas.height);
  gl.useProgram(blit.p); gl.activeTexture(gl.TEXTURE0 + 6); gl.bindTexture(gl.TEXTURE_2D, accum.tex);
  gl.uniform1i(blit.u.uTex, 6); gl.uniform2f(blit.u.uInv, 1 / canvas.width, 1 / canvas.height);
  gl.drawArrays(gl.TRIANGLES, 0, 3);
}

const MAX_PIX = 2.4e6, IDLE_SAMPLES = 12;
let lastT = 0, stillMode = false;
function frame(t) {
  raf = 0; if (stillMode) return;
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  let cw = Math.round(canvas.clientWidth * dpr), chh = Math.round(canvas.clientHeight * dpr);
  const cap = Math.sqrt(Math.min(1, MAX_PIX / (cw * chh))); cw = Math.round(cw * cap); chh = Math.round(chh * cap);
  if (canvas.width !== cw || canvas.height !== chh) { canvas.width = cw; canvas.height = chh; }
  if (playing) stepPlay(t);
  const moving = performance.now() - lastInput < 220 || !!playing;
  if (moving) {
    const dt = t - lastT;
    if (lastT && dt < 400) { if (dt > 48) moveScale = Math.max(0.2, moveScale * 0.88); else if (dt < 24) moveScale = Math.min(1, moveScale * 1.05); }
    lastT = t;
    ensureAccum(Math.max(2, Math.round(cw * moveScale)), Math.max(2, Math.round(chh * moveScale)));
    updateCamera(); frameN = 0;
    const sun = drawScene(accum.w, accum.h, QUALITY.move, 0); present(); updateHud(sun);
    schedule();
  } else {
    lastT = 0; ensureAccum(cw, chh);
    if (frameN < IDLE_SAMPLES) {
      updateCamera();
      const sun = drawScene(cw, chh, QUALITY.still, frameN); present();
      if (frameN === 0) updateHud(sun);
      frameN++; schedule();
    }
  }
}
function schedule() { if (!raf) raf = requestAnimationFrame(frame); }
function touch() { lastInput = performance.now(); frameN = 0; schedule(); }

// ------------------------------------------------------------------ HUD + controls
const fmt = (v, d = 0) => v.toLocaleString('en-US', { maximumFractionDigits: d, minimumFractionDigits: d });
function updateHud(sun) {
  const sk = skyline(), dAbove = sk.h - cam.alt;
  const [bx, by] = [meta.track.bx, meta.track.by], dist = Math.hypot(state.mx - bx, state.my - by) / 1000;
  $('r-dist').textContent = fmt(dist, dist < 20 ? 1 : 0) + ' km';
  $('r-elev').textContent = fmt(cam.ground) + ' m';
  $('r-sky').textContent = (sk.ang >= 0 ? '+' : '') + sk.ang.toFixed(2) + '°';
  $('r-skyd').textContent = fmt(sk.s / 1000, sk.s < 2e4 ? 1 : 0) + ' km away, ' + fmt(dAbove) + ' m above your eye';
  $('r-hor').textContent = fmt(Math.sqrt(2 * R * state.eye) / 1000, 1) + ' km';
  $('r-sun').textContent = sun.el.toFixed(0) + '° high, bearing ' + sun.az.toFixed(0) + '°';
  $('v-d').textContent = state.free ? 'free' : fmt(state.d, state.d < 20 ? 1 : 0) + ' km';
  $('v-eye').textContent = state.eye < 1000 ? fmt(state.eye, state.eye < 10 ? 1 : 0) + ' m' : fmt(state.eye / 1000, 1) + ' km';
  const hh = Math.floor(state.lt), mm = Math.round((state.lt - hh) * 60);
  $('v-lt').textContent = String(hh).padStart(2, '0') + ':' + String(mm).padStart(2, '0');
  $('v-ls').textContent = 'Ls ' + fmt(state.ls) + '° · ' + seasonName(state.ls);
  $('v-tau').textContent = 'τ ' + state.tau.toFixed(2);
  $('v-fov').textContent = fmt(2 * Math.atan(Math.tan(state.fov * D2R / 2) * canvas.width / canvas.height) / D2R) + '° wide';
  drawMap();
}
const seasonName = ls => ['N spring', 'N summer', 'N autumn', 'N winter'][Math.floor(((ls % 360) + 360) % 360 / 90)];

const logMap = (lo, hi) => ({ to: v => Math.log(v / lo) / Math.log(hi / lo) * 1000, from: s => lo * Math.pow(hi / lo, s / 1000) });
const SL = {
  d: { ...logMap(0.5, 230), key: 'd' }, eye: { ...logMap(1.7, 400000), key: 'eye' },
  lt: { to: v => v * 60, from: s => s / 60, key: 'lt' }, ls: { to: v => v, from: s => +s, key: 'ls' },
  tau: { ...logMap(0.1, 3), key: 'tau' }, fov: { to: v => v * 10, from: s => s / 10, key: 'fov' },
};
function syncSliders() { for (const k in SL) $('s-' + k).value = SL[k].to(state[k]); $('c-detail').checked = state.detail > 0; $('c-photo').checked = !!state.photo; $('c-fine').checked = !!state.fine; $('c-clay').checked = state.mode === 1; $('c-ruler').checked = !!state.ruler; }
function faceWall() { state.yaw = meta.track.az; }
function bindUI() {
  for (const k in SL) $('s-' + k).addEventListener('input', e => {
    state[k] = SL[k].from(+e.target.value);
    if (k === 'd') { state.free = false; stopPlay(); }
    touch();
  });
  $('c-detail').addEventListener('change', e => { state.detail = e.target.checked ? 1 : 0; touch(); });
  $('c-clay').addEventListener('change', e => { state.mode = e.target.checked ? 1 : 0; touch(); });
  $('c-photo').addEventListener('change', e => { state.photo = e.target.checked ? 1 : 0; touch(); });
  $('c-fine').addEventListener('change', e => { state.fine = e.target.checked ? 1 : 0; touch(); });
  $('c-ruler').addEventListener('change', e => { state.ruler = e.target.checked ? 1 : 0; touch(); });
  document.querySelectorAll('[data-preset]').forEach(b => b.addEventListener('click', () => {
    const pz = JSON.parse(b.dataset.preset); stopPlay(); Object.assign(state, { free: false, pitch: 4 }, pz); if (pz.yaw === undefined) faceWall(); syncSliders(); touch();
  }));
  $('b-play').addEventListener('click', () => playing ? stopPlay() : startPlay());
  $('b-hide').addEventListener('click', () => document.body.classList.toggle('bare'));
  let drag = null; const pts = new Map(); let pinch = 0;
  canvas.addEventListener('pointerdown', e => { canvas.setPointerCapture(e.pointerId); pts.set(e.pointerId, e); drag = { x: e.clientX, y: e.clientY }; pinch = 0; });
  canvas.addEventListener('pointermove', e => {
    if (!pts.has(e.pointerId)) return; pts.set(e.pointerId, e);
    const k = state.fov / canvas.clientHeight;
    if (pts.size === 2) {
      const [a, b] = [...pts.values()], dd = Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY);
      if (pinch) state.fov = Math.min(90, Math.max(4, state.fov * pinch / dd)); pinch = dd; syncSliders();
    } else if (drag) {
      state.yaw -= (e.clientX - drag.x) * k; state.pitch = Math.max(-89, Math.min(85, state.pitch + (e.clientY - drag.y) * k));
      drag = { x: e.clientX, y: e.clientY };
    }
    touch();
  });
  const up = e => { pts.delete(e.pointerId); drag = null; pinch = 0; };
  canvas.addEventListener('pointerup', up); canvas.addEventListener('pointercancel', up);
  canvas.addEventListener('wheel', e => { e.preventDefault(); state.fov = Math.min(90, Math.max(4, state.fov * Math.exp(e.deltaY * 0.0012))); syncSliders(); touch(); }, { passive: false });
  const keys = new Set();
  addEventListener('keydown', e => { if (e.target.tagName === 'INPUT') return; keys.add(e.key.toLowerCase()); if (!keyTimer) keyTimer = setInterval(keyStep, 16); });
  addEventListener('keyup', e => keys.delete(e.key.toLowerCase()));
  let keyTimer = 0;
  function keyStep() {
    const f = (keys.has('w') || keys.has('arrowup') ? 1 : 0) - (keys.has('s') || keys.has('arrowdown') ? 1 : 0);
    const s = (keys.has('d') || keys.has('arrowright') ? 1 : 0) - (keys.has('a') || keys.has('arrowleft') ? 1 : 0);
    if (!f && !s) { if (!keys.size) { clearInterval(keyTimer); keyTimer = 0; } return; }
    stopPlay();
    const sp = (keys.has('shift') ? 2500 : 250) * (1 + state.eye / 500), y = state.yaw * D2R;
    if (!state.free) { [state.mx, state.my] = trackPos(state.d); state.free = true; }
    state.mx += (Math.sin(y) * f + Math.cos(y) * s) * sp; state.my += (Math.cos(y) * f - Math.sin(y) * s) * sp;
    touch();
  }
  $('map').addEventListener('click', e => {
    const r = e.target.getBoundingClientRect(), L = levels[1], s = L.cell * (L.n - 1);
    state.mx = L.x0 + (e.clientX - r.left) / r.width * s; state.my = L.y0 + (1 - (e.clientY - r.top) / r.height) * s;
    state.free = true; stopPlay(); touch();
  });
  addEventListener('resize', touch);
}
function startPlay() { playing = { t0: 0, d0: Math.max(state.d, 30) > 150 ? state.d : 200 }; state.free = false; faceWall(); state.pitch = 4; $('b-play').textContent = 'Stop'; touch(); }
function stopPlay() { if (playing) { playing = null; $('b-play').textContent = 'Play approach'; syncSliders(); } }
function stepPlay(t) {
  if (!playing.t0) playing.t0 = t;
  const T = 70000, f = Math.min((t - playing.t0) / T, 1), e = f * f * (3 - 2 * f);
  state.d = playing.d0 * Math.pow(2.5 / playing.d0, e);
  $('s-d').value = SL.d.to(state.d);
  if (f >= 1) stopPlay();
}

let mapImg = null;
function drawMap() {
  const c = $('map'), ctx = c.getContext('2d'), W = c.width, L = levels[1], s = L.cell * (L.n - 1);
  if (mapImg) ctx.drawImage(mapImg, 0, 0, W, W); else { ctx.fillStyle = '#222'; ctx.fillRect(0, 0, W, W); }
  const X = x => (x - L.x0) / s * W, Y = y => (1 - (y - L.y0) / s) * W;
  const a = trackPos(230), b = trackPos(0);
  ctx.strokeStyle = 'rgba(255,255,255,.55)'; ctx.lineWidth = 1; ctx.setLineDash([3, 3]);
  ctx.beginPath(); ctx.moveTo(X(a[0]), Y(a[1])); ctx.lineTo(X(b[0]), Y(b[1])); ctx.stroke(); ctx.setLineDash([]);
  const y = state.yaw * D2R, hf = Math.atan(Math.tan(state.fov * D2R / 2) * canvas.width / canvas.height), cx = X(state.mx), cy = Y(state.my);
  ctx.fillStyle = 'rgba(255,255,255,.22)'; ctx.beginPath(); ctx.moveTo(cx, cy);
  ctx.arc(cx, cy, 46, -Math.PI / 2 + y - hf, -Math.PI / 2 + y + hf); ctx.closePath(); ctx.fill();
  ctx.fillStyle = '#fff'; ctx.beginPath(); ctx.arc(cx, cy, 3, 0, 7); ctx.fill();
}

// ------------------------------------------------------------------ boot
async function boot() {
  try {
    if (!gl) throw new Error('This page needs WebGL 2.');
    accum16 = !!(gl.getExtension('EXT_color_buffer_float') || gl.getExtension('EXT_color_buffer_half_float'));
    meta = await (await fetch(DATA + 'meta.json')).json(); R = meta.R;
    const max = gl.getParameter(gl.MAX_TEXTURE_SIZE);
    const say = s => { $('load').textContent = s; };
    for (let i = 0; i < meta.levels.length; i++) {
      say(`Loading Mars topography ${i + 1}/${meta.levels.length}…`);
      const L = meta.levels[i];
      if (L.n > max) throw new Error('GPU texture limit too small for the terrain tiles.');
      levels.push(await loadLevel(L, LUNIT[i]));
    }
    for (let i = 0; i < (meta.photos || []).length; i++) {
      say(`Loading orbital photographs ${i + 1}/${meta.photos.length}…`);
      photos.push(await loadPhoto(meta.photos[i], PUNIT[i]));
    }
    if (meta.detail) detail = await loadLevel(meta.detail, 14);
    say('Compiling renderer…'); await new Promise(r => setTimeout(r, 30));
    prog = program(VERT, FRAG); blit = program(VERT, BLIT);
    quad = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, quad);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    const im = new Image(); im.onload = () => { mapImg = im; drawMap(); }; im.src = 'data/map.png';
    readHash(); if (!location.hash) faceWall();
    bindUI(); syncSliders(); $('load').remove(); document.body.classList.add('ready'); touch();
  } catch (e) { $('load').textContent = 'Could not start: ' + e.message; console.error(e); }
}
function readHash() {
  for (const kv of location.hash.slice(1).split('&')) { const [k, v] = kv.split('='); if (k in state && k !== 'look' && v !== undefined) state[k] = k === 'free' ? v === 'true' : +v; }
}

// Offline stills: OM.still({w,h,samples,quality,...state}) renders in strips and resolves when done.
window.OM = {
  state,
  async still(o = {}) {
    stillMode = true; if (raf) { cancelAnimationFrame(raf); raf = 0; }
    const { w = 1920, h = 1080, samples = 4, quality = 'best', ...st } = o;
    Object.assign(state, st); if (o.yaw === undefined && !o.keepYaw) faceWall();
    canvas.style.width = w + 'px'; canvas.style.height = h + 'px'; canvas.width = w; canvas.height = h;
    ensureAccum(w, h); updateCamera();
    if (!samples) return null;            // camera only: lets a script project points without re-rendering
    const S = 40; let sun;
    for (let n = 0; n < samples; n++) for (let y = 0; y < h; y += S) {
      sun = drawScene(w, h, QUALITY[quality], n, [y, Math.min(S, h - y)]); gl.finish();
      await new Promise(r => setTimeout(r, 0));
    }
    present(); gl.finish(); updateHud(sun);
    const sk = skyline();
    return { cam: { ground: cam.ground, alt: cam.alt, mx: state.mx, my: state.my }, sun: { el: sun.el, az: sun.az }, skyline: sk };
  },
  ground, trackPos, worldFromMap, skylineAt() { updateCamera(); return skyline(); },
  get meta() { return meta; },
  // inverse of worldFromMap: world point -> [map x, map y, altitude]
  mapFromWorld(p) {
    const q = p[0] * p[0] + p[1] * p[1], zr = p[2] + R, s = Math.sqrt(q), k = s > 1e-3 ? R * Math.atan2(s, zr) / s : 1;
    return [p[0] * k, p[1] * k, Math.sqrt(q + zr * zr) - R];
  },
  // map point reached by looking from (mx, my, alt) along yaw/pitch for dist metres
  aim(mx, my, alt, yaw, pitch, dist) {
    const p = worldFromMap(mx, my, alt), F = localFrame(p), y = yaw * D2R, pt = pitch * D2R;
    return this.mapFromWorld([0, 1, 2].map(i => p[i] + dist * (Math.cos(pt) * (Math.sin(y) * F.ex[i] + Math.cos(y) * F.ey[i]) + Math.sin(pt) * F.up[i])));
  },
  // is the map point visible from the last still's camera, or hidden behind terrain?
  visible(mx, my, alt) {
    const P = worldFromMap(mx, my, alt);
    for (let k = 1; k < 240; k++) {
      const f = k / 240, m = this.mapFromWorld([0, 1, 2].map(i => cam.p[i] + (P[i] - cam.p[i]) * f));
      if (m[2] < ground(m[0], m[1]) - 2) return false;
    }
    return true;
  },
  // screen position of a map point at altitude alt for the last rendered still: [x, y, depth]
  project(mx, my, alt) {
    const P = worldFromMap(mx, my, alt), v = [0, 1, 2].map(i => P[i] - cam.p[i]), z = dot(v, cam.fwd);
    const tanF = Math.tan(state.fov * D2R / 2), w = canvas.width, h = canvas.height;
    return [(dot(v, cam.right) / (z * tanF * w / h) + 1) * w / 2, (1 - dot(v, cam.upv) / (z * tanF)) * h / 2, z];
  },
  camInfo() { return { p: cam.p, alt: cam.alt, ground: cam.ground, mx: state.mx, my: state.my }; },
};
boot();
