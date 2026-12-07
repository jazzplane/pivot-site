"""Fine terrain and photo layers from image shading (photoclinometry), tied to the stereo terrain.

  python3 hi_build.py wall    -> l3 (5 m terrain, 20 km) + c3 (2.5 m photo layer) on the scarp
  python3 hi_build.py plain   -> l4 (2 m terrain, 8 km)  + c4 (1 m photo layer) on the plain under the track

Where the photographs are brighter than their surroundings the ground is assumed to tilt toward
the Sun, and that tilt is integrated into height. Long wavelengths, and everything the shading
cannot see (relief running along the Sun's direction), stay with the stereo terrain. The Sun's
direction for each image is fitted against the stereo terrain itself. The photo layers are then
divided by the shading this terrain predicts, so that what is left is albedo and unresolved detail.
"""
import sys, json, numpy as np
from scipy import fft
from scipy.ndimage import zoom
from PIL import Image
from hi_common import *
Image.MAX_IMAGE_PIXELS = None
OUT = "/home/user/pivot-site/olympus/data"
CFG = dict(
    wall=dict(lev="l3", tex="c3", n=4096, cell=5.0, cx=6500.0, cy=-7500.0, tn=8192, strips=["PSP_009238_2025_RED", "ESP_016174_2025_RED"], f=4, hp=25.0),
    plain=dict(lev="l4", tex="c4", n=4096, cell=2.0, cx=-16200.0, cy=-200.0, tn=8192, strips=["ESP_011928_2025_RED", "ESP_027567_2025_RED"], f=4, hp=12.0),
    # north scarp: the HiRISE stereo terrain model DTEEC_003542_2035_005599_2035 (1 m posts) and its orthoimage
    north=dict(lev="l3", tex="c3", n=4096, cell=4.0, cx=73000.0, cy=66000.0, tn=8192, strips=[], f=1, hp=25.0, dtm="NORTH_DTM", ortho="NORTH_ORTHO"),
    foot=dict(lev="l4", tex="c4", n=4096, cell=2.0, cx=72000.0, cy=73600.0, tn=8192, strips=[], f=1, hp=12.0, dtm="NORTH_DTM", ortho="NORTH_ORTHO"))
cfg = CFG[sys.argv[1]]; n, cell = cfg["n"], cfg["cell"]
x0 = cfg["cx"] - (n - 1) / 2 * cell; y0 = cfg["cy"] - (n - 1) / 2 * cell
REG = json.load(open(S + "/data/hirise/register.json"))

def sunvec(az, zen): a, z = np.radians(az), np.radians(zen); return np.array([np.sin(a) * np.sin(z), np.cos(a) * np.sin(z), np.cos(z)])
def shade(z, c, s):
    q, p = np.gradient(z, c); return np.maximum((-p * s[0] - q * s[1] + s[2]) / np.sqrt(1 + p * p + q * q), 0.03).astype(np.float32)
def gvec(z, c, s, sig):
    """d ln(I) / d(slope) for the regional slope: how strongly brightness answers to tilt."""
    q, p = np.gradient(G(z, sig / c), c); num = np.maximum(-p * s[0] - q * s[1] + s[2], 0.08); d = 1 + p * p + q * q
    return -s[0] / num - p / d, -s[1] / num - q / d
def blur_big(a, sig_px, m=None):
    k = max(int(sig_px // 6), 1)
    if k == 1: return G(a, sig_px) if m is None else G(a * m, sig_px) / np.maximum(G(m, sig_px), 1e-3)
    N = a.shape[0] // k * k; r = lambda v: v[:N, :N].reshape(N // k, k, N // k, k).mean((1, 3))
    if m is None: b = G(r(a), sig_px / k)
    else: b = G(r(a * m), sig_px / k) / np.maximum(G(r(m), sig_px / k), 1e-3)
    return zoom(b, a.shape[0] / b.shape[0], order=1).astype(np.float32)
def fit_sun(C, z, c, band, m):
    """Sun azimuth that best explains image contrast C from terrain z (band in px)."""
    bp = lambda a: G(a, band[0]) - G(a, band[1])
    Cb = bp(C * m); zb = bp(z); gy, gx = np.gradient(zb, c); mm = (m > 0.99) & (G(m, band[1]) > 0.9)
    A = np.c_[gx[mm], gy[mm]]; w, *_ = np.linalg.lstsq(A, Cb[mm], rcond=None); r = np.corrcoef(A @ w, Cb[mm])[0, 1]
    # The zenith angle is not fitted: noise in the stereo terrain biases such a fit toward a high Sun,
    # which would exaggerate the recovered relief. MRO images this latitude in mid-afternoon; 55 deg
    # matches the slope response measured on the smooth plain, where the terrain is least noisy.
    return np.degrees(np.arctan2(-w[0], -w[1])) % 360, 55, r
def sfs(z, C, m, c, s, hp, eps=0.35):
    """Replace the short wavelengths of z with those implied by image contrast C, where the shading can see them."""
    a, b = gvec(z, c, s, max(8 * hp, 150.0)); g = np.maximum(np.hypot(a, b), 0.8)   # floor: slopes facing the Sun answer weakly to tilt, do not amplify noise there
    w = np.array([-s[0], -s[1]]); w /= np.hypot(*w)
    Cn = np.clip(G(C, 0.7), -0.6, 0.6) / g * m
    zh = z - G(z, hp / c); ky, kx = np.meshgrid(2 * np.pi * fft.fftfreq(z.shape[0], c), 2 * np.pi * fft.fftfreq(z.shape[1], c), indexing="ij")
    kw = kx * w[0] + ky * w[1]; k2 = kx * kx + ky * ky; H = 1 - np.exp(-k2 * hp * hp / 2)
    den = kw * kw + eps * eps * k2; den[0, 0] = 1
    Zs = fft.fft2(Cn.astype(np.float32), workers=4) * (-1j * kw / den * H)
    Zd = fft.fft2(zh.astype(np.float32), workers=4) * (kw * kw / den)
    d = fft.ifft2(Zs - Zd, workers=4).real.astype(np.float32)
    mf = np.clip(G(m, 3 * hp / c) * 2 - 1, 0, 1)
    return z + d * mf, mf

# ---------- 1. stereo terrain + CTX shading at 20 m on a padded window ----------
L2 = np.load(S + "/work/l2.npy"); pc = 20.0; P = 2048 if abs(cfg["cx"]) < 40000 else 1024
px0 = min(cfg["cx"] - (P - 1) / 2 * pc, 81910.0 - P * pc - 20); py0 = min(cfg["cy"] - (P - 1) / 2 * pc, 81910.0 - P * pc - 20)   # stay inside the CTX tile
PX, PY = grid(px0, py0, P, pc); z20 = sample_grid(L2, -81900.0, -81900.0, 40.0, PX, PY)
c2 = c2_ratio(); i0 = int(round((px0 + 81910) / 20)); j0 = int(round((py0 + 81910) / 20)); C20 = c2[j0:j0 + P, i0:i0 + P] - 1; del c2
m20 = (np.abs(C20) > 1e-3).astype(np.float32); m20 = (G(m20, 2) > 0.98).astype(np.float32)
az, zen, r = fit_sun(C20, z20, pc, (3, 12), m20); print(f"CTX sun: azimuth {az:.0f}, zenith {zen}, r={r:.2f}", flush=True)
sC = sunvec(az, zen); z20s, mf20 = sfs(z20, C20, m20, pc, sC, 60.0)
print("CTX relief added, rms m:", float(np.sqrt(((z20s - z20) ** 2)[mf20 > 0.5].mean())), flush=True)
resC = (1 + C20) / (shade(z20s, pc, sC) / blur_big(shade(z20s, pc, sC), 30)); resC = np.where(m20 > 0, np.clip(resC, 0.4, 1.9), 1.0)

# ---------- 2. fine grid: HiRISE shading ----------
X, Y = grid(x0, y0, n, cell); z = sample_grid(z20s, px0, py0, pc, X, Y); zbase = z.copy()
tn = cfg["tn"]; tc = n * cell / tn; TX, TY = grid(x0 - cell / 2 + tc / 2, y0 - cell / 2 + tc / 2, tn, tc)
tex = sample_grid(resC, px0, py0, pc, TX, TY, order=1); wsum = np.zeros((tn, tn), np.float32); acc = np.zeros((tn, tn), np.float32)
dsum = np.zeros((n, n), np.float32); dw = np.zeros((n, n), np.float32); info = {}
for name in cfg["strips"]:
    sh = REG[name]["shift"]; res = STRIPS[name]["res"]
    I = strip_to_grid(name, X, Y, cfg["f"], sh, pre=cell / res / 2.5); m = (I > 0).astype(np.float32)
    if m.mean() < 0.01: print(name, "no overlap"); continue
    C = I / np.maximum(blur_big(I, 150.0 / cell, m), 1e-6) - 1; C *= m
    az, zen, r = fit_sun(C, z, cell, (40.0 / cell, 160.0 / cell), m); s = sunvec(az, zen)
    zs, mf = sfs(z, C, m, cell, s, cfg["hp"]); dsum += (zs - z) * mf; dw += mf
    print(f"{name}: cover {m.mean():.2f}, sun azimuth {az:.0f}, zenith {zen}, r={r:.2f}, relief rms {float(np.sqrt(((zs - z) ** 2)[mf > 0.5].mean())):.2f} m", flush=True)
    info[name] = dict(az=float(az), zen=int(zen), r=float(r), cover=float(m.mean())); np.save(f"{S}/work/hi/{cfg['lev']}_{name}_sun.npy", s)
z = z + dsum / np.maximum(dw, 1.0)
if cfg.get("dtm"):                                             # measured HiRISE stereo terrain, tied to the wider terrain at long wavelengths
    d = strip_to_grid(cfg["dtm"], X, Y, 1, REG[cfg["dtm"]]["shift"], pre=cell / STRIPS[cfg["dtm"]]["res"] / 2.5); mk = (d > 0).astype(np.float32); hd = d - 10000.0
    off = blur_big((z - hd) * mk, 400.0 / cell) / np.maximum(blur_big(mk, 400.0 / cell), 1e-3)
    w = np.clip(G(mk, 60.0 / cell) * 2 - 1, 0, 1) * mk; print(f"HiRISE stereo terrain: cover {mk.mean():.2f}, offset to CTX stereo {float((off * mk).sum() / mk.sum()):.1f} m, rms difference after tie {float(np.sqrt((((hd + off - z) ** 2) * mk).sum() / mk.sum())):.1f} m", flush=True)
    z = z * (1 - w) + (hd + off) * w; del d, hd, off
    name = cfg["ortho"]; I = strip_to_grid(name, X, Y, 1, REG[name]["shift"], pre=cell / STRIPS[name]["res"] / 2.5); m = (I > 0).astype(np.float32) * (w > 0.99)
    C = (I / np.maximum(blur_big(I, 150.0 / cell, m), 1e-6) - 1) * m; az, zen, r = fit_sun(C, z, cell, (20.0 / cell, 80.0 / cell), m)
    print(f"{name}: sun azimuth {az:.0f}, shading vs terrain r={r:.2f}", flush=True); info[name] = dict(az=float(az), zen=int(zen), r=float(r), cover=float(m.mean())); np.save(f"{S}/work/hi/{cfg['lev']}_{name}_sun.npy", sunvec(az, zen)); del I, C
for name in info:                                              # photo layer, divided by the shading the final terrain predicts
    s = np.load(f"{S}/work/hi/{cfg['lev']}_{name}_sun.npy"); sh = REG[name]["shift"]; res = STRIPS[name]["res"]
    I = strip_to_grid(name, TX, TY, cfg["f"], sh, pre=max(tc / res / 2.5, 0.0) if tc > res else 0.0); m = (I > 0).astype(np.float32)
    T = I / np.maximum(blur_big(I, 600.0 / tc, m), 1e-6)
    Sp = zoom(shade(z, cell, s), tn / n, order=1); Sp = Sp / np.maximum(blur_big(Sp, 600.0 / tc), 1e-6)
    r = np.clip(T / Sp, 0.35, 2.0); wf = np.clip(G(m, 40.0 / tc) * 2 - 1, 0, 1) * m
    acc += r * wf; wsum += wf; del I, T, Sp, r
tex = np.where(wsum > 0, (acc + tex * np.clip(1 - wsum, 0, 1)) / np.maximum(wsum + np.clip(1 - wsum, 0, 1), 1e-6), tex)
np.save(f"{S}/work/hi/{cfg['lev']}.npy", z); np.save(f"{S}/work/hi/{cfg['lev']}_base.npy", zbase); np.save(f"{S}/work/hi/{cfg['tex']}_cov.npy", (wsum > 0.5)[::8, ::8])

# ---------- 3. write ----------
hmin = float(np.floor(z.min())) - 1; hstep = (float(z.max()) + 1 - hmin) / 65535.0
q = np.round((z - hmin) / hstep).astype(np.uint16); rgb = np.zeros((n, n, 3), np.uint8); rgb[..., 0] = q >> 8; rgb[..., 1] = q & 255
Image.fromarray(rgb).save(f"{OUT}/{cfg['lev']}.png", optimize=True)
Image.fromarray(np.clip(tex[::-1] * 127.5, 0, 255).astype(np.uint8)).save(f"{OUT}/{cfg['tex']}.jpg", quality=88)
json.dump(dict(level=dict(file=cfg["lev"] + ".png", n=n, cell=cell, x0=x0, y0=y0, hmin=hmin, hstep=hstep, hmax=float(z.max())),
               photo=dict(file=cfg["tex"] + ".jpg", x0=x0 - cell / 2, y0=y0 - cell / 2, size=n * cell, strength=1.0, gray=True),
               strips=info, hiriseCoverage=float((wsum > 0.5).mean())), open(f"{S}/work/hi/{cfg['lev']}_meta.json", "w"), indent=1)
print("done", cfg["lev"], "relief vs stereo rms", float(np.sqrt(((z - zbase) ** 2).mean())), "HiRISE cover", float((wsum > 0.5).mean()))
