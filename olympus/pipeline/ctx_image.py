"""Photo texture for the scarp: mosaic the 20 m CTX orthoimages that come with the stereo terrain
models (USGS Astrogeology ARD). Each image is reduced to local contrast (image / its own 600 m blur),
which removes exposure differences between orbits and leaves the fine surface detail."""
import os, json, numpy as np, rasterio, concurrent.futures as cf
from scipy.ndimage import gaussian_filter, map_coordinates, distance_transform_edt
from PIL import Image
S = os.environ.get("OM_WORK", "./work")
R = 3394000.0; LAT0, LON0 = 22.10, 222.40; REQC = 3396190.0; d2m = np.pi * REQC / 180
N, CELL, X0 = 8192, 20.0, -81920.0                         # texture covers [-81.92, 81.92] km
la0, lo0 = np.radians(LAT0), np.radians(LON0)
def fwd(lat, lon):
    la, dl = np.radians(lat), np.radians(lon) - lo0
    cc = np.sin(la0) * np.sin(la) + np.cos(la0) * np.cos(la) * np.cos(dl); c = np.arccos(np.clip(cc, -1, 1))
    k = np.where(c > 1e-9, c / np.sin(np.maximum(c, 1e-9)), 1.0) * R
    return k * np.cos(la) * np.sin(dl), k * (np.cos(la0) * np.sin(la) - np.sin(la0) * np.cos(la) * np.cos(dl))
def inv(x, y):
    rho = np.hypot(x, y); c = rho / R
    lat = np.arcsin(np.cos(c) * np.sin(la0) + y * np.sin(c) * np.cos(la0) / np.maximum(rho, 1e-9))
    lon = lo0 + np.arctan2(x * np.sin(c), rho * np.cos(la0) * np.cos(c) - y * np.sin(la0) * np.sin(c))
    return np.degrees(lat), np.degrees(lon)
sel = json.load(open(S + "/data/ctx/selected.json"))
def load(e):
    url = e["url"].replace("-DEM-geoid-adj.tif", "-DRG.tif")
    for _ in range(4):
        try:
            with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="4"):
                with rasterio.open("/vsicurl/" + url) as ds: return e, ds.read(1), ds.bounds, ds.nodata
        except Exception as ex: err = ex
    return e, None, None, str(err)
acc = np.zeros((N, N), np.float32); wsum = np.zeros((N, N), np.float32); used = 0
with cf.ThreadPoolExecutor(4) as ex:
    for e, a, b, nd in ex.map(load, sel):
        if a is None: print("skip", e["name"][:40], nd); continue
        ok = np.isfinite(a) & (a > 0.005) & (a != nd)
        if ok.sum() < 5000: continue
        L = np.where(ok, np.log(np.maximum(a, 1e-3)), 0).astype(np.float32); w = ok.astype(np.float32)
        low = gaussian_filter(L, 30) / np.maximum(gaussian_filter(w, 30), 1e-3)
        det = np.where(ok, L - low, 0).astype(np.float32)             # log local contrast
        fe = np.minimum(distance_transform_edt(ok), 60).astype(np.float32) / 60
        wt = fe ** 4 * (30.0 / max(e.get("mad", 30), 15)) ** 1
        H, W = a.shape; res = (b.right - b.left) / W
        cx, cy = fwd(np.array([b.bottom, b.bottom, b.top, b.top]) / d2m, np.array([b.left, b.right, b.left, b.right]) / d2m + 360)
        i0 = max(int((cx.min() - X0) / CELL) - 2, 0); i1 = min(int((cx.max() - X0) / CELL) + 3, N)
        j0 = max(int((cy.min() - X0) / CELL) - 2, 0); j1 = min(int((cy.max() - X0) / CELL) + 3, N)
        if i1 <= i0 or j1 <= j0: continue
        for r0 in range(j0, j1, 1024):
            r1 = min(r0 + 1024, j1)
            XX, YY = np.meshgrid(X0 + (np.arange(i0, i1) + 0.5) * CELL, X0 + (np.arange(r0, r1) + 0.5) * CELL)
            lat, lon = inv(XX, YY)
            px = ((lon - 360) * d2m - b.left) / res - 0.5; py = (b.top - lat * d2m) / res - 0.5
            inb = (px > 0) & (px < W - 1) & (py > 0) & (py < H - 1)
            v = map_coordinates(det, [py, px], order=1, mode="nearest"); ww = map_coordinates(wt, [py, px], order=1, mode="nearest") * inb
            acc[r0:r1, i0:i1] += v * ww; wsum[r0:r1, i0:i1] += ww
        used += 1
        if used % 25 == 0: print(used, "images", flush=True)
cov = wsum > 1e-4
det = np.where(cov, acc / np.maximum(wsum, 1e-4), 0)
soft = np.clip(wsum / 0.05, 0, 1)                           # fade to neutral at coverage edges
ratio = np.exp(det * soft)
print("used", used, "coverage %.1f%%" % (100 * cov.mean()), "ratio pct", np.percentile(ratio[cov], [1, 25, 50, 75, 99]))
np.save(S + "/work/ctx_img_cov.npy", cov)
img = np.clip(ratio * 0.5 * 255 + 0.5, 0, 255).astype(np.uint8)[::-1]        # stored as ratio/2, north up
Image.fromarray(img).save(S + "/out/c2.jpg", quality=88, optimize=True)
Image.fromarray(img[::8, ::8]).save(S + "/work/c2_small.png")
print(os.path.getsize(S + "/out/c2.jpg") / 1e6, "MB")
