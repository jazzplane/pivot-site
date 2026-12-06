// Multiple scattering in the Martian dust haze.
//
// Plane-parallel successive-orders-of-scattering solver, run in the browser whenever the Sun
// or the dust loading changes. Single scattering is integrated exactly along each (curved)
// view ray in the shader; this supplies everything beyond it:
//   jms : source function of scattering orders >= 2 (incl. light bounced off the ground),
//         tabulated over (direction cosine vs. local vertical, optical-depth level), RGB
//   ed  : diffuse sky irradiance on a horizontal surface at each level, RGB
// Radiometric units: solar irradiance F0 = pi, so a perfect white Lambertian plate facing
// the Sun above the atmosphere has radiance 1.

function gaussLegendre01(n) {
  const x = new Float64Array(n), w = new Float64Array(n);
  for (let i = 0; i < n; i++) {
    let z = Math.cos(Math.PI * (i + 0.75) / (n + 0.5)), pp = 1;
    for (let it = 0; it < 60; it++) {
      let p1 = 1, p2 = 0;
      for (let j = 1; j <= n; j++) { const p3 = p2; p2 = p1; p1 = ((2 * j - 1) * z * p2 - (j - 1) * p3) / j; }
      pp = n * (z * p1 - p2) / (z * z - 1);
      const dz = p1 / pp; z -= dz;
      if (Math.abs(dz) < 1e-14) break;
    }
    x[i] = 0.5 * (z + 1); w[i] = 1 / ((1 - z * z) * pp * pp);   // mapped to (0,1)
  }
  return { x, w };
}
const hg = (c, g) => (1 - g * g) / Math.pow(1 + g * g - 2 * g * c, 1.5);

export function buildAtmoLUT({ tau, om, g1, g2, gf, mu0, air, alb, NT = 32, NQ = 16, NMU = 64 }) {
  const { x, w } = gaussLegendre01(NQ), nd = 2 * NQ;
  const nu = new Float64Array(nd), wt = new Float64Array(nd);
  for (let j = 0; j < NQ; j++) { nu[j] = -x[j]; wt[j] = w[j]; nu[NQ + j] = x[j]; wt[NQ + j] = w[j]; }
  const jms = new Float32Array(NMU * NT * 4), ed = new Float32Array(NT * 4);
  const NPHI = 96, cphi = new Float64Array(NPHI);
  for (let k = 0; k < NPHI; k++) cphi[k] = Math.cos(Math.PI * (k + 0.5) / NPHI);
  const mub = -Math.max(mu0, 0.02);              // direct beam travels downward
  const dt = tau / (NT - 1);
  const order = Array.from({ length: nd }, (_, i) => i).sort((a, b) => nu[a] - nu[b]);

  for (let ch = 0; ch < 3; ch++) {
    const phase = c => (1 - gf) * hg(c, g1[ch]) + gf * hg(c, g2);
    const azavg = (a, b) => {
      const sa = Math.sqrt(1 - a * a), sb = Math.sqrt(1 - b * b); let s = 0;
      for (let k = 0; k < NPHI; k++) s += phase(a * b + sa * sb * cphi[k]);
      return s / NPHI;
    };
    const P = new Float64Array(nd * nd), Pb = new Float64Array(nd);
    for (let j = 0; j < nd; j++) {
      let s = 0;
      for (let i = 0; i < nd; i++) { P[i * nd + j] = azavg(nu[i], nu[j]); s += wt[i] * P[i * nd + j]; }
      for (let i = 0; i < nd; i++) P[i * nd + j] *= 2 / s;      // conserve energy on this quadrature
    }
    { let s = 0; for (let i = 0; i < nd; i++) { Pb[i] = azavg(nu[i], mub); s += wt[i] * Pb[i]; }
      for (let i = 0; i < nd; i++) Pb[i] *= 2 / s; }

    let J = new Float64Array(NT * nd), Jn = new Float64Array(NT * nd);
    const I = new Float64Array(NT * nd), Jsum = new Float64Array(NT * nd), Edn = new Float64Array(NT);
    for (let k = 0; k < NT; k++) {
      const b = Math.exp(-k * dt * air);
      for (let i = 0; i < nd; i++) J[k * nd + i] = om[ch] * 0.25 * Pb[i] * b;   // om/(4pi) * P * F0
    }
    let groundE = Math.max(mu0, 0) * Math.PI * Math.exp(-tau * air);           // direct beam on the ground
    for (let n = 1; n <= 80; n++) {
      // formal solution of the transfer equation for this order
      for (let j = 0; j < NQ; j++) {                 // downward streams, from the top
        const e = Math.exp(-dt / x[j]); I[j] = 0;
        for (let k = 1; k < NT; k++)
          I[k * nd + j] = I[(k - 1) * nd + j] * e + 0.5 * (J[(k - 1) * nd + j] + J[k * nd + j]) * (1 - e);
      }
      const refl = alb[ch] / Math.PI * groundE;      // Lambertian ground
      for (let j = NQ; j < nd; j++) {                // upward streams, from the ground
        const e = Math.exp(-dt / x[j - NQ]); I[(NT - 1) * nd + j] = refl;
        for (let k = NT - 2; k >= 0; k--)
          I[k * nd + j] = I[(k + 1) * nd + j] * e + 0.5 * (J[(k + 1) * nd + j] + J[k * nd + j]) * (1 - e);
      }
      let fd = 0, mx = 0;
      for (let k = 0; k < NT; k++) {
        let f = 0;
        for (let j = 0; j < NQ; j++) f += wt[j] * x[j] * I[k * nd + j];
        Edn[k] += 2 * Math.PI * f; if (k === NT - 1) fd = 2 * Math.PI * f;
      }
      groundE = fd;
      for (let k = 0; k < NT; k++) for (let i = 0; i < nd; i++) {
        let s = 0; for (let j = 0; j < nd; j++) s += wt[j] * P[i * nd + j] * I[k * nd + j];
        const v = 0.5 * om[ch] * s; Jn[k * nd + i] = v; Jsum[k * nd + i] += v; if (v > mx) mx = v;
      }
      const t = J; J = Jn; Jn = t;
      if (mx < 2e-6) break;
    }
    for (let k = 0; k < NT; k++) {
      ed[k * 4 + ch] = Edn[k];
      for (let m = 0; m < NMU; m++) {               // resample onto a uniform direction grid
        const v = -1 + 2 * (m + 0.5) / NMU; let a = 0;
        while (a < nd - 2 && nu[order[a + 1]] < v) a++;
        const n0 = nu[order[a]], n1 = nu[order[a + 1]];
        const f = Math.min(Math.max((v - n0) / (n1 - n0), 0), 1);
        jms[(k * NMU + m) * 4 + ch] = Jsum[k * nd + order[a]] * (1 - f) + Jsum[k * nd + order[a + 1]] * f;
      }
    }
  }
  return { jms, ed, NT, NMU };
}
