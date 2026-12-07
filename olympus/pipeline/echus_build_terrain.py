"""Echus Chasma terrain levels on the local azimuthal-equidistant grid (adapted from build_terrain.py and build_l2.py).
  l0  400 m, 2048^2  HRSC+MOLA blend DEM
  l1  200 m, 2048^2  HRSC+MOLA blend DEM
  l2   40 m, 4096^2  stacked CTX stereo DTMs, cleaned, gaps filled smoothly from the 200 m DEM
usage: OM_WORK=<scratch> python3 echus_build_terrain.py"""
import os, json, numpy as np
from scipy.ndimage import map_coordinates, gaussian_filter, median_filter, binary_erosion, binary_dilation, zoom, label, distance_transform_edt
from echus_common import *
os.makedirs(OUT, exist_ok=True)
SUB = [(-.25, -.25), (.25, -.25), (-.25, .25), (.25, .25)]
def level(name, N, cell, cx, cy, sampler):
    x = cx + (np.arange(N) - (N - 1) / 2) * cell; y = cy + (np.arange(N) - (N - 1) / 2) * cell
    h = np.zeros((N, N), np.float32); extra = np.zeros((N, N), np.float32)
    for r0 in range(0, N, 512):
        acc = 0; ex = 0
        for dx, dy in SUB:
            XX, YY = np.meshgrid(x + dx * cell, y[r0:r0 + 512] + dy * cell); la, lo = inv_aeqd(XX, YY)
            v, c = sampler(la, lo); acc = acc + v; ex = ex + c
        h[r0:r0 + 512] = acc / 4; extra[r0:r0 + 512] = ex / 4
    hmin, hstep, hmax = save_height(h, f"{OUT}/{name}.png"); np.save(f"{E}/work/{name}.npy", h)
    return dict(file=name + ".png", n=N, cell=cell, x0=float(x[0]), y0=float(y[0]), hmin=hmin, hstep=hstep, hmax=hmax), extra
L0, _ = level("l0", 2048, 400.0, L0C[0], L0C[1], lambda la, lo: (blend_at(la, lo), 0.0))
L1, _ = level("l1", 2048, 200.0, 0.0, 0.0, lambda la, lo: (blend_at(la, lo), 0.0))

# ---------- CTX mosaic (20 m equirectangular): clean, then fill gaps from the 200 m DEM
mj = json.load(open(E + "/work/ctx_mos.json")); X0, Y1, P, W, H = mj["X0"], mj["Y1"], mj["P"], mj["W"], mj["H"]
mos = np.load(E + "/work/ctx_mos.npy"); cnt = np.load(E + "/work/ctx_cnt.npy")
xs = X0 + (np.arange(W) + 0.5) * P; ys = Y1 - (np.arange(H) + 0.5) * P
ref = np.empty_like(mos)
for r0 in range(0, H, 1024):
    LA, LO = np.meshgrid(ys[r0:r0 + 1024] / d2m, xs / d2m + 360, indexing="ij"); ref[r0:r0 + 1024] = blend_at(LA, LO, order=3)
D = mos - ref; valid = np.isfinite(D); raw = float(valid.mean()); del mos
# (a) local-consistency outliers
k = 8; Hc, Wc = H // k, W // k
with np.errstate(all="ignore"): Dm = np.nanmedian(D[:Hc * k, :Wc * k].reshape(Hc, k, Wc, k), axis=(1, 3))
wg = np.isfinite(Dm).astype(np.float32)
sm = gaussian_filter(np.where(wg > 0, Dm, 0) * wg, 4) / np.maximum(gaussian_filter(wg, 4), 1e-3)
Dmed = median_filter(np.where(wg > 0, Dm, sm), size=9)
Dl = zoom(Dmed, k, order=1); Dl = np.pad(Dl, ((0, max(H - Dl.shape[0], 0)), (0, max(W - Dl.shape[1], 0))), mode="edge")[:H, :W]
with np.errstate(invalid="ignore"): valid &= ~(np.abs(D - Dl) > np.where(cnt <= 2, 70, 160))
del Dl, Dm, Dmed, sm
# (b) gross blunders: connected blobs that disagree wildly with the 200 m DEM
with np.errstate(invalid="ignore"): big = valid & (np.abs(D) > 200)
lab, n = label(big)
mx = np.zeros(n + 1, np.float32); np.maximum.at(mx, lab.ravel(), np.abs(np.where(big, D, 0)).ravel()); sz = np.bincount(lab.ravel(), minlength=n + 1)
bad = np.where((mx > 900) | ((mx > 700) & (sz < 10000)))[0]; bad = bad[bad > 0]
valid &= ~binary_dilation(np.isin(lab, bad), iterations=12); del lab, big
# (c) ragged single-DEM fringes, small islands
valid &= ~((cnt <= 1) & ~binary_erosion(valid, iterations=10))
lab, n = label(valid); sz = np.bincount(lab.ravel()); valid &= sz[lab] > 2500; del lab
D = np.where(valid, D, 0).astype(np.float32)
# (d) despike
med = median_filter(D, size=5); sp = valid & (np.abs(D - med) > 40); D[sp] = med[sp]; del med
print("CTX mosaic: raw %.1f%%, kept %.1f%%, blunder blobs %d, spikes %d" % (100 * raw, 100 * valid.mean(), len(bad), sp.sum()))
np.save(E + "/work/ctx_valid.npy", valid)
np.save(E + "/work/ctx_clean.npy", np.where(valid, ref + D, np.nan).astype(np.float32))    # for echus_measure.py
# (e) push-pull fill of the difference field (smooth, continuous across gap edges)
def pushpull(v, w):
    if min(v.shape) <= 2 or w.min() > 0: return np.where(w > 0, v / np.maximum(w, 1e-6), 0)
    h2, w2 = (v.shape[0] + 1) // 2, (v.shape[1] + 1) // 2
    pv = np.zeros((h2 * 2, w2 * 2), np.float32); pw = np.zeros_like(pv); pv[:v.shape[0], :v.shape[1]] = v; pw[:w.shape[0], :w.shape[1]] = w
    cv = pv.reshape(h2, 2, w2, 2).sum((1, 3)); cw = pw.reshape(h2, 2, w2, 2).sum((1, 3))
    up = zoom(pushpull(cv, cw), 2, order=1)[:v.shape[0], :v.shape[1]]
    a = np.clip(w, 0, 1)
    return a * np.where(w > 0, v / np.maximum(w, 1e-6), 0) + (1 - a) * up
wv = valid.astype(np.float32); Df = pushpull(D * wv, wv); del wv
hole = ~valid
for _ in range(3):
    g = gaussian_filter(Df, 4); Df = np.where(hole, g, Df)
# far from any CTX data the offset relaxes to zero, i.e. to the 200 m DEM itself
dist_out = distance_transform_edt(hole); Df *= np.exp(-(dist_out / 400.0) ** 2).astype(np.float32); del dist_out   # 8 km
dist = distance_transform_edt(valid); t = np.clip(dist / 12, 0, 1).astype(np.float32); del dist
g = gaussian_filter(Df, 3)
ctx = (ref + np.where(valid, t * D + (1 - t) * g, Df)).astype(np.float32); del D, Df, g, t, ref
vf = valid.astype(np.float32)
def ctx_at(lat, lon):
    px = ((lon - 360) * d2m - X0) / P - 0.5; py = (Y1 - lat * d2m) / P - 0.5
    inside = (px > 4) & (px < W - 5) & (py > 4) & (py < H - 5)
    v = map_coordinates(ctx, [py, px], order=1, mode="nearest")
    return np.where(inside, v, blend_at(lat, lon)), np.where(inside, map_coordinates(vf, [py, px], order=1, mode="nearest"), 0)
L2, cov = level("l2", 4096, 40.0, L2C[0], L2C[1], ctx_at)
np.save(E + "/work/l2_cov.npy", cov)
meta = dict(R=R, lat0=LAT0, lon0=LON0, levels=[L0, L1, L2], ctxCoverage=float(cov.mean()))
json.dump(meta, open(OUT + "/meta_levels.json", "w"), indent=1)
for l in (L0, L1, L2): print(l["file"], l["n"], l["cell"], "hmin %.0f hmax %.0f step %.3f" % (l["hmin"], l["hmax"], l["hstep"]), "%.1f MB" % (os.path.getsize(f"{OUT}/{l['file']}") / 1e6))
print("CTX stereo coverage of the 40 m tile %.1f%%" % (100 * cov.mean()))
import resource; print("peak RSS %.1f GB" % (resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6))
