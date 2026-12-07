"""Measure the walls of Echus Chasma: where they are tallest and steepest, and how steep at each data scale.
  200 m  HRSC+MOLA blend DEM            (echus_fetch_blend.py)   whole chasma
  20 m   stacked CTX stereo DTMs        (echus_ctx_mosaic.py)    where pairs exist
  1 m    HiRISE DTM DTEEC_042624_1790_069316_1790 (upper south wall and rim)
usage: OM_WORK=<scratch> python3 echus_measure.py  -> prints a report, writes <scratch>/echus/work/measure.json"""
import os, json, numpy as np, rasterio
from scipy.ndimage import gaussian_filter, map_coordinates, label, maximum as lmax, minimum as lmin, sum as lsum
S = os.environ.get("OM_WORK", "./work"); E = S + "/echus"
REQ = 3396190.0; d2m = np.pi * REQ / 180
res = 0.003374120830641; lonW = 270.00129903651805; latN = 9.999595105501896
CELL = res * d2m                                              # 200 m (the box is within 2 deg of the equator: cos(lat) > 0.999)
a = np.load(E + "/data/blend_ec.npy").astype(np.float32)
def rc(lat, lon): return (latN - lat) / res - 0.5, (lon - lonW) / res - 0.5
def ll(r, c): return latN - (r + .5) * res, lonW + (c + .5) * res
def pct(s): return [round(float(v), 1) for v in np.percentile(s, [50, 90, 99, 99.9])]
def slope_deg(z, cell):
    gy, gx = np.gradient(z, cell); return np.degrees(np.arctan(np.hypot(gx, gy)))
def faces(z, sl, thr, cell, valid=None):
    """connected regions (8-neighbour) steeper than thr: relief of the tallest, and its size"""
    m = sl > thr
    if valid is not None: m &= valid
    lab, n = label(m, structure=np.ones((3, 3)))
    if n == 0: return dict(thr=thr, n=0, relief=0.0)
    idx = np.arange(1, n + 1)
    rel = lmax(z, lab, idx) - lmin(z, lab, idx); cnt = lsum(m, lab, idx)
    j = np.argsort(-rel)[:5]
    out = dict(thr=thr, n=int(n), frac=float(m.mean() if valid is None else m.sum() / max(valid.sum(), 1)),
               relief=float(rel[j[0]]), top5=[round(float(v)) for v in rel[j]], area_m2=float(cnt[j[0]] * cell * cell))
    rr, cc = np.nonzero(lab == idx[j[0]]); out["rc"] = [float(rr.mean()), float(cc.mean())]
    return out
rep = {}

# ---------- 1. 200 m: profiles down the fall line from every steep cell of the chasma walls
r0, r1, c0, c1 = int(rc(5.5, 0)[0]), int(rc(-1.6, 0)[0]), int(rc(0, 278.0)[1]), int(rc(0, 283.0)[1])
sm = gaussian_filter(a, 5); gy, gx = np.gradient(sm, CELL); ssm = np.degrees(np.arctan(np.hypot(gx, gy)))
sl200 = slope_deg(a, CELL)
cand = np.argwhere(ssm[r0:r1, c0:c1] > 15)[::5] + [r0, c0]
ds = 100.0; n = int(40e3 / ds); t = np.arange(-n, n + 1) * ds / CELL; rows = []
for r, c in cand:
    g = np.array([gy[r, c], gx[r, c]]); g /= np.hypot(*g)                 # uphill unit vector (row, col)
    pr = map_coordinates(a, [r + g[0] * t, c + g[1] * t], order=1, mode="nearest")
    ms = lambda i0, i1: np.degrees(np.arctan((pr[i1] - pr[i0]) / ((i1 - i0) * ds)))
    lo = n                                                               # foot: where the next 1 and 2 km below are both under 7 deg
    while lo > 20 and (ms(lo - 10, lo) > 7 or ms(lo - 20, lo) > 7): lo -= 1
    hi = n                                                               # rim: likewise above
    while hi < 2 * n - 20 and (ms(hi, hi + 10) > 7 or ms(hi, hi + 20) > 7): hi += 1
    if hi - lo < 5: continue
    fl = ll(r + g[0] * t[lo], c + g[1] * t[lo]); rl = ll(r + g[0] * t[hi], c + g[1] * t[hi])
    rows.append((pr[hi] - pr[lo], (hi - lo) * ds, pr[lo], pr[hi], fl[0], fl[1], rl[0], rl[1], np.degrees(np.arctan2(g[1], -g[0])) % 360))
P = np.array(rows)
P = P[(P[:, 2] > -1100) & ~((P[:, 5] > 281.45) & (P[:, 4] < -0.2)) & (P[:, 4] < 5.2)]   # floor of Echus only (drops Hebes Chasma)
mean = np.degrees(np.arctan(P[:, 0] / P[:, 1]))
def top(order, k=6, sep=0.08):
    seen = []; out = []
    for i in order:
        if any(np.hypot(P[i, 4] - s[0], P[i, 5] - s[1]) < sep for s in seen): continue
        seen.append((P[i, 4], P[i, 5]))
        out.append(dict(relief=round(float(P[i, 0])), run=round(float(P[i, 1])), mean=round(float(mean[i]), 1), foot=round(float(P[i, 2])), rim=round(float(P[i, 3])),
                        footLat=round(float(P[i, 4]), 3), footLon=round(float(P[i, 5]), 3), rimLat=round(float(P[i, 6]), 3), rimLon=round(float(P[i, 7]), 3), az=round(float(P[i, 8]))))
        if len(out) >= k: break
    return out
rep["tallest_200m"] = top(np.argsort(-P[:, 0]))
rep["steepest_over_4km_200m"] = top(np.argsort(-(mean * (P[:, 0] > 4000))))
rep["steepest_over_3km_200m"] = top(np.argsort(-(mean * (P[:, 0] > 3000))))
band = {}
for la in np.arange(-1.0, 5.01, 1.0):
    m = (P[:, 4] >= la) & (P[:, 4] < la + 1)
    if m.any(): j = np.argmax(np.where(m, P[:, 0], 0)); band["%g..%g" % (la, la + 1)] = [round(float(P[j, 0])), round(float(P[j, 4]), 2), round(float(P[j, 5]), 2)]
rep["max_relief_by_latitude_200m"] = band
print("TALLEST walls, 200 m DEM"); [print("  ", x) for x in rep["tallest_200m"]]
print("STEEPEST walls taller than 4 km"); [print("  ", x) for x in rep["steepest_over_4km_200m"]]
print("STEEPEST walls taller than 3 km"); [print("  ", x) for x in rep["steepest_over_3km_200m"]]
print("max relief by latitude band", band)

# wall = ground steeper than 15 deg at the 1 km scale, inside a box
BOX = {"south wall (lon 280.50-281.10)": (280.50, 281.10, -1.12, -0.74),
       "south-east corner (lon 280.60-281.20)": (280.60, 281.20, -0.50, 0.00),
       "south end of the chasma": (279.10, 281.40, -1.15, 0.60)}
rep["slope_200m"] = {}
for k, (lo0, lo1, la0, la1) in BOX.items():
    i0, i1, j0, j1 = int(rc(la1, 0)[0]), int(rc(la0, 0)[0]), int(rc(0, lo0)[1]), int(rc(0, lo1)[1])
    w = ssm[i0:i1, j0:j1] > 15
    if k.startswith("south end"):
        LA, LO = np.meshgrid(latN - (np.arange(i0, i1) + .5) * res, lonW + (np.arange(j0, j1) + .5) * res, indexing="ij")
    f50 = faces(a[i0:i1, j0:j1], sl200[i0:i1, j0:j1], 50, CELL, w); f60 = faces(a[i0:i1, j0:j1], sl200[i0:i1, j0:j1], 60, CELL, w)
    rep["slope_200m"][k] = dict(pct=pct(sl200[i0:i1, j0:j1][w]), max=float(sl200[i0:i1, j0:j1][w].max()), cells=int(w.sum()), over50=f50["relief"], over60=f60["relief"])
    print("200 m slopes,", k, rep["slope_200m"][k])

# ---------- 2. CTX stereo, 20 m. Two versions of the stack are measured:
#   "consensus": raw per-pixel robust stack, only where at least 3 models agree (independent of the 200 m DEM)
#   "clean":     the mosaic as cleaned for the 40 m viewer level (outliers against the 200 m DEM removed)
del a, sm, gy, gx, sl200
from scipy.ndimage import binary_erosion
mj = json.load(open(E + "/work/ctx_mos.json")); X0, Y1, Pm, W, H = mj["X0"], mj["Y1"], mj["P"], mj["W"], mj["H"]
def mrc(lat, lon): return (Y1 - lat * d2m) / Pm - 0.5, ((lon - 360) * d2m - X0) / Pm - 0.5
rep["ctx"] = {}
for ver in ("consensus", "clean"):
    if ver == "consensus":
        mos = np.load(E + "/work/ctx_mos.npy"); cnt = np.load(E + "/work/ctx_cnt.npy"); mos[cnt < 3] = np.nan
    else:
        if not os.path.exists(E + "/work/ctx_clean.npy"): continue
        mos = np.load(E + "/work/ctx_clean.npy"); cnt = np.load(E + "/work/ctx_cnt.npy")
    for k, (lo0, lo1, la0, la1) in BOX.items():
        i0, i1, j0, j1 = [int(round(v)) for v in (mrc(la1, 0)[0], mrc(la0, 0)[0], mrc(0, lo0)[1], mrc(0, lo1)[1])]
        i0, j0 = max(i0, 0), max(j0, 0); z = mos[i0:i1, j0:j1]; v = np.isfinite(z)
        # the same "wall" definition, from the 200 m DEM resampled to this grid
        LA = (Y1 - (np.arange(i0, i0 + z.shape[0]) + .5) * Pm) / d2m; LO = (X0 + (np.arange(j0, j0 + z.shape[1]) + .5) * Pm) / d2m + 360
        rr, cc = np.meshgrid(rc(LA, 0)[0], rc(0, LO)[1], indexing="ij")
        wall = map_coordinates(ssm, [rr, cc], order=1) > 15; del rr, cc
        zz = np.where(v, z, 0); h2, w2 = z.shape[0] // 2, z.shape[1] // 2
        for base in ("20m", "40m"):
            if base == "20m": zb, vb, wb, cell, sc = zz, v, wall, Pm, 1
            else:
                zb = zz[:h2 * 2, :w2 * 2].reshape(h2, 2, w2, 2).mean((1, 3)); vb = v[:h2 * 2, :w2 * 2].reshape(h2, 2, w2, 2).all((1, 3))
                wb = wall[:h2 * 2:2, :w2 * 2:2]; cell = 2 * Pm; sc = 2
            sl = slope_deg(zb, cell); ok = binary_erosion(vb, iterations=2) & wb          # gradients need valid neighbours
            key = f"{ver} {base} {k}"; cover = float((v & wall).sum() / max(wall.sum(), 1))
            if ok.sum() < 1000: rep["ctx"][key] = dict(cover=cover); continue
            f50 = faces(zb, sl, 50, cell, ok); f60 = faces(zb, sl, 60, cell, ok)
            def where(f):
                if not f.get("rc"): return None
                return [round(float((Y1 - (i0 + f["rc"][0] * sc + .5) * Pm) / d2m), 4), round(float((X0 + (j0 + f["rc"][1] * sc + .5) * Pm) / d2m + 360), 4)]
            rep["ctx"][key] = dict(cover=cover, pct=pct(sl[ok]), max=float(sl[ok].max()),
                over45=float((sl[ok] > 45).mean()), over50=float((sl[ok] > 50).mean()), over60=float((sl[ok] > 60).mean()),
                face50=dict(relief=f50["relief"], top5=f50.get("top5"), at=where(f50)), face60=dict(relief=f60["relief"], top5=f60.get("top5"), at=where(f60)),
                models_median=float(np.median(cnt[i0:i1, j0:j1][v & wall])))
            print("CTX", key, json.dumps(rep["ctx"][key]))
    del mos, cnt
del ssm

# ---------- 3. HiRISE DTM, 1 m: upper south wall and rim at 280.74 E
fn = E + "/data/hirise/DTEEC_042624_1790_069316_1790_A01.tif"
if os.path.exists(fn):
    with rasterio.open(fn) as dsr:
        z = dsr.read(1); nd = dsr.nodata; b = dsr.bounds; px = dsr.res[0]
    v = np.isfinite(z) & (z > -1e30) & (z != nd); z = np.where(v, z, np.nan).astype(np.float32)
    print("HiRISE DTM: %.2f m posts, %d x %d, elevation %.0f..%.0f m, lat %.3f..%.3f lon %.3f..%.3f" % (px, z.shape[1], z.shape[0], np.nanmin(z), np.nanmax(z), b.bottom / d2m, b.top / d2m, b.left / d2m + 360, b.right / d2m + 360))
    rep["hirise"] = dict(product="DTEEC_042624_1790_069316_1790_A01", post=px, zmin=float(np.nanmin(z)), zmax=float(np.nanmax(z)),
                         lat=[b.bottom / d2m, b.top / d2m], lon=[b.left / d2m + 360, b.right / d2m + 360])
    for name, k in (("1m", 1), ("2m", 2), ("4m", 4)):
        if k > 1:
            h2, w2 = z.shape[0] // k, z.shape[1] // k
            zk = z[:h2 * k, :w2 * k].reshape(h2, k, w2, k).mean((1, 3))
        else: zk = z
        vk = np.isfinite(zk); zf = np.where(vk, zk, 0)
        s = slope_deg(zf, px * k); ok = binary_erosion(vk, iterations=2)
        # wall = steeper than 15 deg at the 100 m scale (separates the wall from the plateau behind the rim)
        g = gaussian_filter(zf, 50 / (px * k)); wgt = gaussian_filter(vk.astype(np.float32), 50 / (px * k))
        sw = slope_deg(g / np.maximum(wgt, 1e-3), px * k); wall = ok & (sw > 15) & (wgt > 0.98); del g, sw, wgt
        f50 = faces(zf, s, 50, px * k, wall); f60 = faces(zf, s, 60, px * k, wall)
        def where(f):
            if not f.get("rc"): return None
            return [round(float((b.top - (f["rc"][0] + .5) * px * k) / d2m), 4), round(float((b.left + (f["rc"][1] + .5) * px * k) / d2m + 360), 4)]
        rep["hirise"][name] = dict(wall_km2=float(wall.sum() * (px * k) ** 2 / 1e6), wall_z=[float(zf[wall].min()), float(zf[wall].max())], pct=pct(s[wall]), max=float(s[wall].max()),
            over45=float((s[wall] > 45).mean()), over50=float((s[wall] > 50).mean()), over60=float((s[wall] > 60).mean()),
            face50=dict(relief=f50["relief"], top5=f50.get("top5"), area_m2=f50.get("area_m2"), at=where(f50)),
            face60=dict(relief=f60["relief"], top5=f60.get("top5"), area_m2=f60.get("area_m2"), at=where(f60)))
        print("HiRISE", name, json.dumps(rep["hirise"][name])); del s, zf, wall, ok, vk
json.dump(rep, open(E + "/work/measure.json", "w"), indent=1)
import resource; print("peak RSS %.1f GB" % (resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6))
