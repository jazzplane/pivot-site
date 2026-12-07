"""Surface colour and tone for Echus Chasma from Viking Orbiter imagery (adapted from build_color.py).
  cg.jpg  colour of the wide area: Viking global colour mosaic (925 m)
  c0.jpg  tone detail of the chasma and its surroundings: Viking MDIM 2.1 image mosaic (232 m), as a ratio to its own 30 km mean
Both are stored as ratio/2. The colour ratio is taken against the same reference as the Olympus Mons dataset
(the bright dust plains within 400 km of that mountain's centre, in the same mosaic), because meta.albedo is
the reflectance measured for that dust; the ratio then carries how much darker or redder this region is.
usage: OM_WORK=<scratch> python3 echus_build_color.py"""
import os, numpy as np
from scipy.ndimage import map_coordinates, gaussian_filter
from PIL import Image
from echus_common import *
def meta(path): return {k: float(v) for k, v in (l.split("=") for l in open(path).read().split())}
def sample(src, m, x0, y0, cell, n, chans):
    out = np.zeros((len(chans), n, n), np.float32)
    for r0 in range(0, n, 512):
        X, Y = np.meshgrid(x0 + (np.arange(n) + 0.5) * cell, y0 + (np.arange(r0, min(r0 + 512, n)) + 0.5) * cell)
        lat, lon = inv_aeqd(X, Y); lon = (lon - m["lon_west"]) % 360
        py = (m["lat_north"] - lat) / m["res_deg"] - 0.5; px = lon / m["res_deg"] - 0.5
        for k, c in enumerate(chans): out[k, r0:r0 + 512] = map_coordinates(src[c], [py, px], order=1, mode="nearest")
    return out
# --- reference: the Olympus dust, exactly as build_color.py defines it, from the global mosaic it used
def olympus_ref():
    g = np.load(S + "/data/viking/vik925.npy", mmap_mode="r"); m = meta(S + "/data/viking/vik925.txt")
    Ro = 3394000.0; a0, o0 = np.radians(22.10), np.radians(222.40)
    x = np.arange(215e3 - 400e3, 215e3 + 400e3, 1350.0) + 675; y = np.arange(-200e3 - 400e3, -200e3 + 400e3, 1350.0) + 675
    X, Y = np.meshgrid(x, y); near = np.hypot(X - 215e3, Y + 200e3) < 400e3
    rho = np.hypot(X, Y); c = rho / Ro
    lat = np.degrees(np.arcsin(np.cos(c) * np.sin(a0) + Y * np.sin(c) * np.cos(a0) / np.maximum(rho, 1e-9)))
    lon = np.degrees(o0 + np.arctan2(X * np.sin(c), rho * np.cos(a0) * np.cos(c) - Y * np.sin(a0) * np.sin(c)))
    py = (m["lat_north"] - lat) / m["res_deg"] - 0.5; px = ((lon - m["lon_west"]) % 360) / m["res_deg"] - 0.5
    r0, r1, c0, c1 = int(py.min()) - 4, int(py.max()) + 5, int(px.min()) - 4, int(px.max()) + 5
    out = []
    for b in range(3):
        sub = gaussian_filter(np.asarray(g[b, r0:r1, c0:c1], dtype=np.float32), 0.6)
        v = map_coordinates(sub, [py - r0, px - c0], order=1, mode="nearest")
        out.append(np.median(((v / 255.0) ** 2.2)[near]))
    return np.array(out)
ref = olympus_ref()
# --- wide colour
g = np.load(E + "/data/viking/vik925.npy").astype(np.float32); mg = meta(E + "/data/viking/vik925.txt")
g = np.stack([gaussian_filter(c, 0.6) for c in g])
N = 4096; cg = sample(g, mg, -2764800.0, -2764800.0, 1350.0, N, [0, 1, 2]); del g
lin = (cg / 255.0) ** 2.2
ratio = (lin / ref[:, None, None]) ** 0.85
yy, xx = np.mgrid[0:N, 0:N]; near = np.hypot(-2764800 + (xx + 0.5) * 1350, -2764800 + (yy + 0.5) * 1350) < 400e3
print("colour ref (Olympus dust)", ref, "ratio within 400 km of the site", [float(np.median(ratio[c][near])) for c in range(3)],
      "ratio pct", np.percentile(ratio[:, ::4, ::4], [1, 50, 99], axis=(1, 2)).T)
Image.fromarray(np.clip(np.moveaxis(ratio, 0, 2) * 127.5 + 0.5, 0, 255).astype(np.uint8)[::-1]).save(OUT + "/cg.jpg", quality=90, optimize=True)
del cg, lin, ratio
# --- tone detail around the chasma (footprint of the 400 m level)
v = np.load(E + "/data/viking/vik232.npy").astype(np.float32).mean(axis=0, keepdims=True); mv = meta(E + "/data/viking/vik232.txt")
t = sample(v, mv, L0C[0] - 409600.0, L0C[1] - 409600.0, 200.0, 4096, [0])[0]
t = t / gaussian_filter(t, 150)                      # remove mosaic-scale brightness steps (30 km)
ratio0 = np.clip(t, 0.2, 2.0) ** 0.9
print("tone ratio pct", np.percentile(ratio0, [1, 25, 50, 75, 99]))
Image.fromarray(np.clip(ratio0 * 127.5 + 0.5, 0, 255).astype(np.uint8)[::-1]).save(OUT + "/c0.jpg", quality=90, optimize=True)
for f in ("cg.jpg", "c0.jpg"): print(f, os.path.getsize(OUT + "/" + f) / 1e6, "MB")
