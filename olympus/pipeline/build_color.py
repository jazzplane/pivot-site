"""Surface colour and tone from Viking Orbiter imagery, resampled to the local map grid.
  cg.jpg  colour of the wide area: Viking global colour mosaic (925 m), as a ratio to the dust around Olympus Mons
  c0.jpg  tone detail of the mountain and its surroundings: Viking MDIM 2.1 image mosaic (232 m), as a ratio to its mean
Both are stored as ratio/2 so they can be averaged linearly; the absolute surface reflectance stays the
value measured from Mars Express HRSC."""
import os, numpy as np
from scipy.ndimage import map_coordinates, gaussian_filter
from PIL import Image
S = os.environ.get("OM_WORK", "./work"); OUT = S + "/out"
R = 3394000.0; la0, lo0 = np.radians(22.10), np.radians(222.40)
def inv(x, y):
    rho = np.hypot(x, y); c = rho / R
    lat = np.arcsin(np.cos(c) * np.sin(la0) + y * np.sin(c) * np.cos(la0) / np.maximum(rho, 1e-9))
    lon = lo0 + np.arctan2(x * np.sin(c), rho * np.cos(la0) * np.cos(c) - y * np.sin(la0) * np.sin(c))
    return np.degrees(lat), np.degrees(lon)
def meta(tag): return {k: float(v) for k, v in (l.split("=") for l in open(f"{S}/data/viking/{tag}.txt").read().split())}
def sample(src, m, x0, y0, cell, n, chans):
    out = np.zeros((len(chans), n, n), np.float32)
    for r0 in range(0, n, 512):
        X, Y = np.meshgrid(x0 + (np.arange(n) + 0.5) * cell, y0 + (np.arange(r0, min(r0 + 512, n)) + 0.5) * cell)
        lat, lon = inv(X, Y); lon = (lon - m["lon_west"]) % 360
        py = (m["lat_north"] - lat) / m["res_deg"] - 0.5; px = lon / m["res_deg"] - 0.5
        for k, c in enumerate(chans): out[k, r0:r0 + 512] = map_coordinates(src[c], [py, px], order=1, mode="nearest")
    return out
# --- wide colour
g = np.load(S + "/data/viking/vik925.npy").astype(np.float32); mg = meta("vik925")
g = np.stack([gaussian_filter(c, 0.6) for c in g])
N = 4096; cg = sample(g, mg, -2764800.0, -2764800.0, 1350.0, N, [0, 1, 2])
lin = (cg / 255.0) ** 2.2
# reference: the bright dust plains and flanks within 400 km of the mountain's centre
yy, xx = np.mgrid[0:N, 0:N]; X = -2764800 + (xx + 0.5) * 1350; Y = -2764800 + (yy + 0.5) * 1350
near = np.hypot(X - 215e3, Y + 200e3) < 400e3
ref = np.array([np.median(lin[c][near]) for c in range(3)])
ratio = (lin / ref[:, None, None]) ** 0.85
print("colour ref", ref, "ratio pct", np.percentile(ratio, [1, 50, 99], axis=(1, 2)).T)
Image.fromarray(np.clip(np.moveaxis(ratio, 0, 2) * 127.5 + 0.5, 0, 255).astype(np.uint8)[::-1]).save(OUT + "/cg.jpg", quality=90, optimize=True)
# --- tone detail around the mountain
v = np.load(S + "/data/viking/vik232.npy").astype(np.float32).mean(axis=0, keepdims=True); mv = meta("vik232")
t = sample(v, mv, -279600.0, -539600.0, 200.0, 4096, [0])[0]
t = t / gaussian_filter(t, 150)                      # remove mosaic-scale brightness steps (30 km)
ratio0 = np.clip(t, 0.2, 2.0) ** 0.9
print("tone ratio pct", np.percentile(ratio0, [1, 25, 50, 75, 99]))
Image.fromarray(np.clip(ratio0 * 127.5 + 0.5, 0, 255).astype(np.uint8)[::-1]).save(OUT + "/c0.jpg", quality=90, optimize=True)
for f in ("cg.jpg", "c0.jpg"): print(f, os.path.getsize(OUT + "/" + f) / 1e6, "MB")
