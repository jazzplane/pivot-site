"""Wide-area level for the view from orbit: MOLA MEGDR (128 px/deg tile where it reaches, 16 px/deg global
elsewhere) resampled to the same local azimuthal-equidistant grid as the other levels."""
import os, json, numpy as np
from scipy.ndimage import map_coordinates
from PIL import Image
S = os.environ.get("OM_WORK", "./work"); OUT = S + "/out"
R = 3394000.0; LAT0, LON0 = 22.10, 222.40
N, CELL = 3072, 1800.0

hi = np.fromfile(S + "/data/mola/megt44n180hb.img", dtype=">i2").reshape(5632, 11520).astype(np.float32)
hi = hi.reshape(1408, 4, 2880, 4).mean(axis=(1, 3))            # 32 px/deg, 44N..0N, 180E..270E
lo = np.fromfile(S + "/data/mola/megt90n000eb.img", dtype=">i2").reshape(2880, 5760).astype(np.float32)
lo = np.concatenate([lo, lo[:, :8]], axis=1)                    # wrap in longitude

x = (np.arange(N) - (N - 1) / 2) * CELL
h = np.zeros((N, N), np.float32)
la0 = np.radians(LAT0)
for r0 in range(0, N, 256):
    X, Y = np.meshgrid(x, x[r0:r0 + 256])
    rho = np.hypot(X, Y); c = rho / R
    lat = np.degrees(np.arcsin(np.cos(c) * np.sin(la0) + Y * np.sin(c) * np.cos(la0) / np.maximum(rho, 1e-9)))
    lon = (LON0 + np.degrees(np.arctan2(X * np.sin(c), rho * np.cos(la0) * np.cos(c) - Y * np.sin(la0) * np.sin(c)))) % 360
    vl = map_coordinates(lo, [(90 - lat) * 16 - 0.5, lon * 16 - 0.5], order=1, mode="nearest")
    vh = map_coordinates(hi, [(44 - lat) * 32 - 0.5, (lon - 180) * 32 - 0.5], order=1, mode="nearest")
    d = np.minimum(np.minimum(lat - 0, 44 - lat), np.minimum(lon - 180, 270 - lon))   # degrees inside the fine tile
    w = np.clip(d / 1.5, 0, 1); w = w * w * (3 - 2 * w)
    h[r0:r0 + 256] = vl + (vh - vl) * w
hmin = float(np.floor(h.min())) - 1; hstep = (float(h.max()) + 1 - hmin) / 65535.0
q = np.round((h - hmin) / hstep).astype(np.uint16)
rgb = np.zeros((N, N, 3), np.uint8); rgb[..., 0] = q >> 8; rgb[..., 1] = q & 255
Image.fromarray(rgb).save(OUT + "/lg.png", optimize=True)
np.save(S + "/work/lg.npy", h)
lv = dict(file="lg.png", n=N, cell=CELL, x0=float(x[0]), y0=float(x[0]), hmin=hmin, hstep=hstep, hmax=float(h.max()))
json.dump(lv, open(OUT + "/meta_lg.json", "w"), indent=1)
print(lv, os.path.getsize(OUT + "/lg.png") / 1e6, "MB")
# check against the 200 m level near the summit and on the plain
l0 = np.load(S + "/work/l0.npy")
for (px, py) in [(211e3, -204e3), (-60e3, 16e3), (130e3, -130e3)]:
    i0 = int(round((px + 279400) / 400)); j0 = int(round((py + 539400) / 400))
    ig = int(round(px / CELL + (N - 1) / 2)); jg = int(round(py / CELL + (N - 1) / 2))
    print("check", px, py, "L0 %.0f  LG %.0f" % (l0[j0, i0], h[jg, ig]))
