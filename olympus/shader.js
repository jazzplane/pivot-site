// Fragment shader: ground-level ray-march of the real Olympus Mons heightfield on a
// spherical planet, lit by a physically based dusty atmosphere. No images are drawn or
// generated anywhere: every pixel is a ray traced against measured topography.
export const VERT = `#version 300 es
in vec2 aPos;
void main(){ gl_Position = vec4(aPos, 0.0, 1.0); }`;

export const BLIT = `#version 300 es
precision highp float;
uniform sampler2D uTex; uniform vec2 uInv;
out vec4 o;
void main(){ o = vec4(texture(uTex, gl_FragCoord.xy*uInv).rgb, 1.0); }`;

export const FRAG = `#version 300 es
precision highp float; precision highp int; precision highp sampler2D;
out vec4 fragColor;

uniform vec2 uRes, uJit;
uniform vec3 uCam, uRight, uUpV, uFwd;
uniform float uTanF, uPix;
uniform float uR, uHmaxT;
uniform sampler2D uH0, uH1, uH2, uH3;   // 400 m, 200 m, 40 m, and the wide 1.8 km level
uniform vec4 uL0, uL1, uL2, uL3;      // x0, y0, cell, n
uniform vec2 uE0, uE1, uE2, uE3;      // hmin, hstep
uniform sampler2D uH4, uH5, uHD;        // fine levels from image shading: 5 m on the wall, 2 m on the plain; repeating 2 m sample
uniform vec4 uL4, uL5, uLD;             // (uLD: 0, 0, cell, n)
uniform vec2 uE4, uE5, uED;
uniform float uFine;                    // 1 = use the fine levels
uniform vec3 uSun;
uniform float uTau, uHd, uZref;
uniform vec3 uTauR, uOm, uG1;
uniform float uG2, uGf;
uniform sampler2D uJms, uEd;
uniform vec3 uAlb;
uniform float uExpo, uStepRel, uDetail, uAlpha, uVex;
uniform int uMaxSteps, uNA, uShSteps, uMode;
uniform sampler2D uCG, uC0, uC2;    // photo textures: wide colour, regional tone, 20 m detail (all stored as ratio/2, north up)
uniform vec4 uCGb, uC0b, uC2b;      // x0, y0, size (m), strength (0 = off)
uniform sampler2D uC3, uC4;         // HiRISE layers on the wall (2.5 m) and the plain (1 m), shading removed
uniform vec4 uC3b, uC4b;
uniform float uBlur;                // metres the camera travels during one exposure
uniform float uSeed, uGrain;
uniform vec3 uRulP, uRulA;          // ruler base (world), axis
uniform vec2 uRulS;                // height, radius (0 = off)

const float PI = 3.14159265358979;

float hash(vec2 p){ p = fract(p*vec2(0.1031, 0.1030)); p += dot(p, p.yx + 33.33); return fract((p.x + p.y)*p.x); }

// ---------------------------------------------------------------- rocks (procedural, optional)
// Real geometry near the camera: rounded stones resting on the surface. Sizes and numbers follow the
// rock size-frequency model of Golombek & Rapp (1997) for 4 % rock cover, a low value suited to
// dust-mantled plains. Each size class is dropped once its stones shrink to about a pixel.
float gRockT = -1.0;                 // distance from the camera for the sample being evaluated (-1 = no rocks)
float rockLayer(vec2 m, int i, out vec2 grad, out float tone){
  float c = i == 0 ? 0.22 : (i == 1 ? 0.6 : (i == 2 ? 1.5 : 4.0)), prob = i == 0 ? 0.34 : (i == 1 ? 0.5 : (i == 2 ? 0.37 : 0.13));
  grad = vec2(0.0); tone = 1.0;
  float w = (1.0 - smoothstep(0.55, 1.0, gRockT*uPix*1.5/(0.1*c)))*(1.0 - smoothstep(0.02, 0.08, uBlur/c));
  if (w <= 0.0) return 0.0;
  vec2 id = floor(m/c), f = m/c - id; float k = float(i);
  if (hash(id + 13.7*k + 3.1) > prob) return 0.0;
  vec2 ctr = 0.34 + 0.32*vec2(hash(id.yx + 51.3 + k), hash(id + 91.1 + 2.0*k));
  float hr = hash(id*1.7 + 7.7 + k), r = 0.05 + 0.10*hr*hr, an = 6.2832*hash(id + 27.1), el = 0.65 + 0.35*hash(id.yx + 3.3);
  vec2 d = f - ctr, ax = vec2(cos(an), sin(an));
  vec2 dl = vec2(dot(d, ax), dot(d, vec2(-ax.y, ax.x))/el);          // elliptical outline
  float q2 = dot(dl, dl)/(r*r);
  if (q2 >= 1.0) return 0.0;
  float tall = 0.5 + 0.45*hash(id + 61.7), hh = sqrt(1.0 - q2);
  vec2 gl = -dl/(r*max(hh, 0.3));                                      // d(height)/d(local coords), in units of r
  for (int j = 0; j < 3; j++){                                         // a few flat faces make it a broken stone, not a dome
    float fj = float(j), a2 = 6.2832*hash(id + 17.3*fj + 2.2), sl = 0.5 + 1.3*hash(id.yx + 9.1*fj), of = 0.42 + 0.5*hash(id + 33.3*fj + 1.1);
    vec2 n = vec2(cos(a2), sin(a2)); float pl = of - sl*dot(n, dl)/r;
    if (pl < hh){ hh = pl; gl = -sl*n; }
  }
  if (hh <= 0.0) return 0.0;
  gl *= tall;
  grad = w*(ax*gl.x + vec2(-ax.y, ax.x)*gl.y/el);
  tone = mix(1.0, 0.52 + 0.3*hash(id + 5.5), w*smoothstep(0.0, 0.25, hh));
  return w*tall*r*c*hh;
}
float rockH(vec2 m){
  if (gRockT < 0.0 || uDetail <= 0.0) return 0.0;
  vec2 g; float tn, h = 0.0;
  for (int i = 0; i < 4; i++) h = max(h, rockLayer(m, i, g, tn));
  return h;
}

// ---------------------------------------------------------------- terrain
float fetchH(sampler2D s, ivec2 p, vec2 e){
  vec2 rg = texelFetch(s, p, 0).rg;
  return e.x + (rg.r*65280.0 + rg.g*255.0)*e.y;
}
float bil(sampler2D s, vec4 L, vec2 e, vec2 m){
  vec2 u = clamp((m - L.xy)/L.z, vec2(0.0), vec2(L.w - 1.001));
  vec2 f = floor(u), w = u - f; ivec2 i = ivec2(f);
  float a = fetchH(s, i, e), b = fetchH(s, i + ivec2(1,0), e);
  float c = fetchH(s, i + ivec2(0,1), e), d = fetchH(s, i + ivec2(1,1), e);
  return mix(mix(a, b, w.x), mix(c, d, w.x), w.y);
}
float inside(vec4 L, vec2 m){
  vec2 u = (m - L.xy)/(L.z*(L.w - 1.0));
  vec2 d = min(u, 1.0 - u);
  return smoothstep(0.0, 1.0, clamp(min(d.x, d.y)/0.04, 0.0, 1.0));
}
// height above the areoid at map position m; cell = grid spacing of the data used there
float terrainBase(vec2 m, out float cell){
  float w2 = inside(uL2, m);
  if (w2 >= 1.0){ cell = uL2.z; return bil(uH2, uL2, uE2, m); }
  float w1 = inside(uL1, m);
  float h;
  if (w1 >= 1.0){ h = bil(uH1, uL1, uE1, m); cell = uL1.z; }
  else {
    float w0 = inside(uL0, m);
    if (w0 >= 1.0){ h = bil(uH0, uL0, uE0, m); cell = uL0.z; }
    else {
      h = bil(uH3, uL3, uE3, m); cell = uL3.z;
      if (w0 > 0.0){ h = mix(h, bil(uH0, uL0, uE0, m), w0); cell = uL0.z; }
    }
    if (w1 > 0.0){ h = mix(h, bil(uH1, uL1, uE1, m), w1); cell = uL1.z; }
  }
  if (w2 > 0.0){ h = mix(h, bil(uH2, uL2, uE2, m), w2); cell = uL2.z; }
  return h;
}
// fine relief for the plain outside the HiRISE strips: a real 2 km sample, repeated (modelled, part of "detail")
float gDet = 0.0;                     // weight of that sample for the point being evaluated (fades with distance)
float detailH(vec2 m){
  vec2 u = m/uLD.z; vec2 f = floor(u), w = u - f; ivec2 n = ivec2(int(uLD.w)), i = ivec2(mod(f, uLD.w));
  ivec2 j = ivec2((i.x + 1) % n.x, (i.y + 1) % n.y);
  float a = fetchH(uHD, i, uED), b = fetchH(uHD, ivec2(j.x, i.y), uED);
  float c = fetchH(uHD, ivec2(i.x, j.y), uED), d = fetchH(uHD, j, uED);
  return mix(mix(a, b, w.x), mix(c, d, w.x), w.y);
}
float terrainHC(vec2 m, out float cell){
  float wA = 0.0, wB = 0.0;
  if (uFine > 0.0){
    wA = inside(uL4, m);
    if (wA >= 1.0){ cell = uL4.z; return bil(uH4, uL4, uE4, m)*uVex; }
    wB = inside(uL5, m);
    if (wB >= 1.0){ cell = uL5.z; return bil(uH5, uL5, uE5, m)*uVex; }
  }
  float h = terrainBase(m, cell);
  if (gDet > 0.0 && uLD.w > 0.0){
    float wd = gDet*(1.0 - max(wA, wB))*smoothstep(-700.0, -1200.0, h);   // the low plain only
    if (wd > 0.0){ h += wd*detailH(m); cell = min(cell, 4.0); }
  }
  if (wA > 0.0){ h = mix(h, bil(uH4, uL4, uE4, m), wA); cell = uL4.z; }
  if (wB > 0.0){ h = mix(h, bil(uH5, uL5, uE5, m), wB); cell = uL5.z; }
  return h*uVex;
}
float terrainH(vec2 m){ float c; return terrainHC(m, c); }

// world point -> (map coords on the azimuthal-equidistant grid, altitude above areoid sphere)
// formulated to stay precise in 32-bit floats at metre scale on a 3394 km sphere
void mapPos(vec3 p, out vec2 m, out float alt){
  float q = dot(p.xy, p.xy), zr = p.z + uR;
  float r = sqrt(q + zr*zr);
  alt = (q + p.z*p.z + 2.0*uR*p.z)/(r + uR);
  float s = sqrt(q);
  m = s > 1e-3 ? p.xy*(uR*atan(s, zr)/s) : p.xy;
}
mat3 localFrame(vec3 v){   // columns: map-east, map-north, up  (v = p + planet centre offset)
  float r = length(v); vec3 up = v/r; float s = length(v.xy);
  vec2 d = s > 1.0 ? v.xy/s : vec2(1.0, 0.0);
  vec3 er = vec3(up.z*d, -s/r), ep = vec3(-d.y, d.x, 0.0);
  return mat3(d.x*er - d.y*ep, d.y*er + d.x*ep, up);
}

float clearance(vec3 ro, vec3 rd, float t, out float alt, out float cell){
  vec2 m; mapPos(ro + rd*t, m, alt);
  return alt - terrainHC(m, cell) - rockH(m);
}
bool march(vec3 ro, vec3 rd, float t0, float tmax, out float tHit){
  float t = t0, alt, cell, palt = 1e9;
  float t1 = t, f1 = 1e9, t2 = t, f2 = 1e9;     // previous two samples
  float lo = t, hi = -1.0;
  for (int i = 0; i < uMaxSteps; i++){
    gRockT = t < 450.0 ? t : -1.0;
    gDet = uDetail > 0.0 ? 1.0 - smoothstep(3000.0, 6000.0, t) : 0.0;
    float f = clearance(ro, rd, t, alt, cell);
    if (f < 0.0){ lo = t1; hi = t; break; }
    if (alt > uHmaxT && alt > palt) return false;
    // clearance went through a minimum: probe between samples so thin crests are not skipped
    if (f1 < f2 && f1 < f && f1 < 0.7*(t - t1)){
      float a, c, ta = 0.5*(t2 + t1), tb = 0.5*(t1 + t);
      if (clearance(ro, rd, ta, a, c) < 0.0){ lo = t2; hi = ta; break; }
      if (clearance(ro, rd, tb, a, c) < 0.0){ lo = t1; hi = tb; break; }
    }
    t2 = t1; f2 = f1; t1 = t; f1 = f; palt = alt;
    t += max(max(f*0.5, t*uStepRel), gRockT > 0.0 && uDetail > 0.0 && uBlur < 0.3 ? 0.0 : min(cell*0.25, t*0.05));
    if (t > tmax) return false;
  }
  if (hi < 0.0) return false;
  for (int i = 0; i < 10; i++){
    float a, c, mid = 0.5*(lo + hi);
    if (clearance(ro, rd, mid, a, c) < 0.0) hi = mid; else lo = mid;
  }
  tHit = 0.5*(lo + hi);
  return true;
}
float shadow(vec3 p, float dist){
  gRockT = -1.0;
  float t = max(4.0, dist*0.0015), res = 1.0, alt, cell;
  float soft = max(0.0031, uPix*2.0);            // Sun's angular radius at Mars
  for (int i = 0; i < uShSteps; i++){
    float f = clearance(p, uSun, t, alt, cell);
    if (f < 0.0) return 0.0;
    res = min(res, f/(t*soft));
    if (alt > uHmaxT || t > 2.5e5) break;
    t += max(max(f*0.6, t*0.04), cell*0.5);
  }
  return smoothstep(0.0, 1.0, clamp(res, 0.0, 1.0));
}
// fraction of the sky dome (cosine weighted) not hidden by surrounding terrain
float skyVis(vec2 m, float h, float e){
  float acc = 0.0;
  for (int i = 0; i < 6; i++){
    float a = float(i)*1.0471976 + 0.4;
    vec2 d = vec2(cos(a), sin(a));
    float t1 = (terrainH(m + d*e) - h)/e;
    float t2 = (terrainH(m + d*e*5.0) - h)/(e*5.0);
    float tn = max(max(t1, t2), 0.0);
    acc += 1.0/(1.0 + tn*tn);                    // cos^2 of horizon angle
  }
  return acc/6.0;
}

// ---------------------------------------------------------------- atmosphere
float hg(float c, float g){ float g2 = g*g; return (1.0 - g2)/pow(1.0 + g2 - 2.0*g*c, 1.5); }
// Chapman grazing-incidence function (Schueler's approximation), column -> slant path factor
float chap(float mu){
  float X = (uR + uZref)/uHd, c = sqrt(0.5*PI*X);
  if (mu >= 0.0) return c/((c - 1.0)*mu + 1.0);
  float s = sqrt(max(1.0 - mu*mu, 0.0));
  return min(2.0*c*exp(min(X*(1.0 - s), 30.0))*sqrt(s) - c/((c - 1.0)*(-mu) + 1.0), 1e4);
}
float topDist(vec3 ro, vec3 rd, float zTop){
  vec3 v = ro + vec3(0.0, 0.0, uR);
  float b = dot(v, rd), c = dot(v, v) - (uR + zTop)*(uR + zTop);
  float d = b*b - c;
  return d > 0.0 ? max(-b + sqrt(d), 0.0) : 0.0;
}
// near root of the ray with the sphere of altitude z (-1 if the ray starts inside or misses)
float shellIn(vec3 ro, vec3 rd, float z){
  vec3 v = ro + vec3(0.0, 0.0, uR);
  float b = dot(v, rd), c = dot(v, v) - (uR + z)*(uR + z);
  if (c <= 0.0) return 0.0;
  float d = b*b - c;
  return (d > 0.0 && b < 0.0) ? -b - sqrt(d) : -1.0;
}
void integrate(vec3 ro, vec3 rd, float tA, float tEnd, out vec3 insc, out vec3 trans){
  float cs = dot(rd, uSun);
  vec3 P = (1.0 - uGf)*vec3(hg(cs, uG1.r), hg(cs, uG1.g), hg(cs, uG1.b)) + uGf*hg(cs, uG2);
  float PR = 0.75*(1.0 + cs*cs);
  vec3 od = vec3(0.0); insc = vec3(0.0);
  float N = float(uNA);
  for (int i = 0; i < uNA; i++){
    float a = (float(i) + 0.5)/N, t, ds;
    if (tA > 0.0){ t = tA + (tEnd - tA)*a; ds = (tEnd - tA)/N; }   // looking in from space: even steps
    else { t = tEnd*a*a; ds = tEnd*2.0*a/N; }
    vec3 p = ro + rd*t, v = p + vec3(0.0, 0.0, uR);
    float q = dot(p.xy, p.xy), r = length(v);
    float z = (q + p.z*p.z + 2.0*uR*p.z)/(r + uR);
    vec3 up = v/r;
    float u = exp(-(z - uZref)/uHd);
    float bd = uTau*u/uHd; vec3 br = uTauR*u/uHd, be = bd + br;
    vec3 Tv = exp(-(od + 0.5*be*ds));
    float mus = dot(up, uSun);
    vec3 Ts = exp(-(uTau + uTauR)*u*chap(mus));
    float lit = (mus < 0.0 && r*sqrt(max(1.0 - mus*mus, 0.0)) < uR + uZref) ? 0.0 : 1.0;
    vec3 S = (bd*uOm*P + br*PR)*0.25*Ts*lit;                      // single scattering, F0 = pi
    S += bd*texture(uJms, vec2(dot(-rd, up)*0.5 + 0.5, clamp(u, 0.0, 1.0))).rgb;  // orders >= 2
    insc += Tv*S*ds; od += be*ds;
  }
  trans = exp(-od);
}

// ---------------------------------------------------------------- surface reflectance from orbital photographs
vec3 photo(sampler2D t, vec4 b, vec2 m, float fp){
  vec2 uv = (m - b.xy)/b.z; uv.y = 1.0 - uv.y;
  float lod = log2(max(fp*float(textureSize(t, 0).x)/b.z, 1.0));
  return 2.0*textureLod(t, clamp(uv, 0.0, 1.0), lod).rgb;
}
vec3 albedoAt(vec2 m, float fp){
  vec3 a = uAlb;
  if (uCGb.w > 0.0) a *= mix(vec3(1.0), photo(uCG, uCGb, m, fp), uCGb.w);
  if (uC0b.w > 0.0){ float w = inside(uL0, m); if (w > 0.0) a *= pow(photo(uC0, uC0b, m, fp).r, uC0b.w*w); }
  float wf = 0.0;
  if (uC3b.w > 0.0){ float w = inside(uL4, m); if (w > 0.0){ a *= pow(photo(uC3, uC3b, m, fp).r, uC3b.w*w); wf = w; } }
  if (uC4b.w > 0.0){ float w = inside(uL5, m); if (w > 0.0){ a *= pow(photo(uC4, uC4b, m, fp).r, uC4b.w*w); wf = max(wf, w); } }
  if (uC2b.w > 0.0){ float w = inside(uL2, m)*(1.0 - wf); if (w > 0.0) a *= pow(photo(uC2, uC2b, m, fp).r, uC2b.w*w); }
  return a;
}

// ---------------------------------------------------------------- sub-grid detail (procedural, optional)
vec3 noised(vec2 x){      // value noise + analytic gradient
  vec2 i = floor(x), f = fract(x), u = f*f*(3.0 - 2.0*f), du = 6.0*f*(1.0 - f);
  float a = hash(i), b = hash(i + vec2(1,0)), c = hash(i + vec2(0,1)), d = hash(i + vec2(1,1));
  return vec3(a + (b - a)*u.x + (c - a)*u.y + (a - b - c + d)*u.x*u.y,
              du*(vec2(b - a, c - a) + (a - b - c + d)*u.yx));
}

vec3 tonemap(vec3 c){
  c *= uExpo;
  vec3 pc = c*(1.0 + c/16.0)/(1.0 + c);                 // per channel: filmic roll-off
  float m = max(max(c.r, c.g), max(c.b, 1e-6));
  vec3 hp = c*((1.0 + m/16.0)/(1.0 + m));               // hue preserving
  c = mix(pc, hp, 0.6);
  return mix(1.055*pow(c, vec3(1.0/2.4)) - 0.055, c*12.92, lessThan(c, vec3(0.0031308)));
}

void main(){
  vec2 px = gl_FragCoord.xy + uJit;
  vec2 ndc = px/uRes*2.0 - 1.0;
  vec3 rd = normalize(uFwd + ndc.x*uTanF*(uRes.x/uRes.y)*uRight + ndc.y*uTanF*uUpV);
  vec3 ro = uCam;
  float tHit; vec3 col, insc, trans;
  // from above the terrain shell, start the march where the ray enters it; from space, same for the air
  float tS = shellIn(ro, rd, uHmaxT), tA = shellIn(ro, rd, uZref + 7.0*uHd);
  bool hit = tS >= 0.0 && march(ro, rd, max(tS*0.9995, 0.25), tS + 9.0e5, tHit);
  float tRul = -1.0, hRul = 0.0; vec3 nRul = vec3(0.0);
  if (uRulS.y > 0.0){
    vec3 oc = ro - uRulP, rp = rd - uRulA*dot(rd, uRulA), op = oc - uRulA*dot(oc, uRulA);
    float rr = dot(rp, rp), tc = -dot(op, rp)/max(rr, 1e-9);
    vec3 cp = op + rp*tc; float d2 = dot(cp, cp);
    if (tc > 0.0 && d2 < uRulS.y*uRulS.y){
      float tr = tc - sqrt((uRulS.y*uRulS.y - d2)/rr);
      float hh = dot(oc + rd*tr, uRulA);
      if (tr > 0.0 && hh > 0.0 && hh < uRulS.x && (!hit || tr < tHit)){ tRul = tr; hRul = hh; nRul = normalize(op + rp*tr); }
    }
  }
  if (tRul > 0.0){
    // true-scale ruler: alternating 1 km bands
    vec3 p = ro + rd*tRul; vec2 m; float alt; mapPos(p, m, alt);
    vec3 up = normalize(p + vec3(0.0, 0.0, uR));
    float u = exp(-(alt - uZref)/uHd), mus = dot(up, uSun);
    vec3 Ts = exp(-(uTau + uTauR)*u*chap(mus));
    vec3 Ed = texture(uEd, vec2(0.5, clamp(u, 0.0, 1.0))).rgb;
    vec3 alb = mod(floor(hRul/1000.0), 2.0) < 0.5 ? vec3(0.92) : vec3(0.75, 0.10, 0.06);
    col = alb/PI*(PI*Ts*(0.35 + 0.65*max(dot(nRul, uSun), 0.0)) + Ed*0.7);
    integrate(ro, rd, max(tA, 0.0), tRul, insc, trans);
    col = col*trans + insc;
  } else if (hit){
    vec3 p = ro + rd*tHit; vec2 m; float alt; mapPos(p, m, alt);
    gDet = uDetail > 0.0 ? 1.0 - smoothstep(3000.0, 6000.0, tHit) : 0.0;
    float cell; float h = terrainHC(m, cell);
    float e = max(cell, tHit*uPix*1.5);
    vec3 nl = normalize(vec3(terrainH(m - vec2(e, 0.0)) - terrainH(m + vec2(e, 0.0)),
                             terrainH(m - vec2(0.0, e)) - terrainH(m + vec2(0.0, e)), 2.0*e));
    mat3 F = localFrame(p + vec3(0.0, 0.0, uR));
    vec3 up = F[2];
    float cosv = max(-dot(rd, F*nl), 0.02), rockSh = 1.0;
    vec3 alb = albedoAt(m, tHit*uPix/sqrt(cosv));
    if (uDetail > 0.0){
      // statistical continuation of roughness below the data's grid spacing; shading only.
      // Octaves fade out before they fall under the pixel's footprint along the ground (its long
      // axis, so nothing smears into streaks at grazing angles) or under the camera's motion blur.
      float fp = max(tHit*uPix/cosv, uBlur); vec2 g = vec2(0.0); float mot = 0.0, lam = 14.0;
      for (int o = 0; o < 8; o++){
        float w = smoothstep(1.5*fp, 5.0*fp, lam);
        if (w > 0.0){ vec3 n = noised(m/lam + 17.0*float(o)); g += w*n.yz*(lam < 0.7 ? 0.11 : 0.05); mot += w*(n.x - 0.5); }
        lam *= 0.45;
      }
      float steep = 1.0 + 2.0*(1.0 - nl.z);
      vec2 gr = vec2(0.0); float albF = 1.0;
      if (tHit < 450.0){
        gRockT = tHit; float h0 = 0.0;
        for (int i = 0; i < 4; i++){ vec2 gi; float ti, hi = rockLayer(m, i, gi, ti); if (hi > h0){ h0 = hi; gr = gi; albF = ti; } }
        vec3 sl = uSun*F; vec2 sxy = normalize(sl.xy + 1e-5); float tanEl = sl.z/max(length(sl.xy), 1e-3);
        float s = 0.02;                                  // short march toward the Sun over the stones only
        for (int i = 0; i < 14; i++){ float o = rockH(m + sxy*s) - h0 - s*tanEl; rockSh = min(rockSh, 1.0 - smoothstep(-0.012 - 0.02*s, 0.0, o)); s *= 1.45; }
      }
      nl = normalize(nl + vec3(-(g*steep + gr)*uDetail, 0.0));
      alb *= (1.0 + 0.025*mot*uDetail)*albF;
    }
    vec3 n = F*nl;
    float u = exp(-(alt - uZref)/uHd), mus = dot(up, uSun);
    vec3 Ts = exp(-(uTau + uTauR)*u*chap(mus));
    float ndl = max(dot(n, uSun), 0.0);
    float sh = ndl > 0.0 ? shadow(p + up*(0.02*e + 0.3), tHit)*mix(1.0, rockSh, uDetail) : 0.0;
    vec3 Ed = texture(uEd, vec2(0.5, clamp(u, 0.0, 1.0))).rgb;
    float vis = skyVis(m, h, max(e, 60.0));
    float Ai = dot(Ts, vec3(1.0/3.0));
    vec3 Edir = PI*Ts*ndl*sh;
    vec3 Esky = Ed*((1.0 - Ai)*vis + Ai*min(ndl/max(mus, 0.06), 3.0)*sh);
    vec3 Ebnc = alb*(PI*Ts*max(mus, 0.0) + Ed)*(1.0 - vis)*0.6;
    col = alb/PI*(Edir + Esky + Ebnc);
    if (uMode == 1) col = vec3(0.5)/PI*(Edir + Esky);             // clay: geometry only
    integrate(ro, rd, max(tA, 0.0), tHit, insc, trans);
    col = col*trans + insc;
  } else {
    float tEnd = topDist(ro, rd, uZref + 7.0*uHd);
    if (tA >= 0.0 && tEnd > tA) integrate(ro, rd, tA, tEnd, insc, trans); else { insc = vec3(0.0); trans = vec3(1.0); }
    col = insc;
    float cs = dot(rd, uSun);
    col += trans*PI*smoothstep(0.99999525 - 3e-6, 0.99999525 + 3e-6, cs)/2.92e-5;   // solar disc
  }
  col = tonemap(col);
  // a little sensor grain (also hides banding in the smooth sky)
  col += (hash(gl_FragCoord.xy + 71.0*uAlpha + 113.0*uSeed) + hash(gl_FragCoord.yx*1.3 + 37.0*uSeed + 5.0) - 1.0)*uGrain/255.0;
  fragColor = vec4(col, uAlpha);
}`;
