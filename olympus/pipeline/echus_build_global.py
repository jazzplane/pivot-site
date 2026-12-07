"""Wide-area level for Echus Chasma (adapted from build_global.py): MOLA MEGDR, four 128 px/deg tiles
(44N..44S, 180E..360E, reduced to 32 px/deg) where they reach and the 16 px/deg global grid elsewhere,
resampled to the local azimuthal-equidistant grid.
usage: OM_WORK=<scratch> python3 echus_build_global.py"""
import os, json, numpy as np
from scipy.ndimage import map_coordinates
from echus_common import *
N, CELL = 3072, 1800.0
def tile(name): return np.fromfile(S + "/data/mola/" + name, dtype=">i2").reshape(5632, 11520).astype(np.float32).reshape(1408, 4, 2880, 4).mean(axis=(1, 3))
hi = np.concatenate([np.concatenate([tile("megt44n180hb.img"), tile("megt44n270hb.img")], axis=1),
                     np.concatenate([tile("megt00n180hb.img"), tile("megt00n270hb.img")], axis=1)], axis=0)   # 32 px/deg, 44N..44S, 180E..360E
lo = np.fromfile(S + "/data/mola/megt90n000eb.img", dtype=">i2").reshape(2880, 5760).astype(np.float32)
lo = np.concatenate([lo, lo[:, :8]], axis=1)                    # wrap in longitude
x = (np.arange(N) - (N - 1) / 2) * CELL
h = np.zeros((N, N), np.float32)
for r0 in range(0, N, 256):
    X, Y = np.meshgrid(x, x[r0:r0 + 256]); lat, lon = inv_aeqd(X, Y); lon = lon % 360
    vl = map_coordinates(lo, [(90 - lat) * 16 - 0.5, lon * 16 - 0.5], order=1, mode="nearest")
    vh = map_coordinates(hi, [(44 - lat) * 32 - 0.5, (lon - 180) * 32 - 0.5], order=1, mode="nearest")
    d = np.minimum(np.minimum(lat + 44, 44 - lat), np.minimum(lon - 180, 360 - lon))   # degrees inside the fine tiles
    w = np.clip(d / 1.5, 0, 1); w = w * w * (3 - 2 * w)
    h[r0:r0 + 256] = vl + (vh - vl) * w
hmin, hstep, hmax = save_height(h, OUT + "/lg.png"); np.save(E + "/work/lg.npy", h)
lv = dict(file="lg.png", n=N, cell=CELL, x0=float(x[0]), y0=float(x[0]), hmin=hmin, hstep=hstep, hmax=hmax)
json.dump(lv, open(OUT + "/meta_lg.json", "w"), indent=1)
print(lv, os.path.getsize(OUT + "/lg.png") / 1e6, "MB")
# check against the 400 m level: chasma floor, plateau south of the wall, Hebes Chasma floor
l0 = np.load(E + "/work/l0.npy"); m0 = json.load(open(OUT + "/meta_levels.json"))["levels"][0]
for (px, py) in [(0.0, 8e3), (0.0, -30e3), (150e3, -10e3), (-200e3, 100e3)]:
    i0 = int(round((px - m0["x0"]) / 400)); j0 = int(round((py - m0["y0"]) / 400))
    ig = int(round(px / CELL + (N - 1) / 2)); jg = int(round(py / CELL + (N - 1) / 2))
    print("check", px, py, "L0 %.0f  LG %.0f" % (l0[j0, i0], h[jg, ig]))
