"""Photo texture for the south end of Echus Chasma (adapted from ctx_image.py): mosaic the CTX orthoimages
that come with the stereo terrain models (USGS Astrogeology ARD). In this region each pair folder holds one
<image>.ortho.tif per image at about 6 m/px; their 4x overviews (23-25 m) are read and resampled to 20 m.
Each image is reduced to local contrast (image / its own 600 m blur), which removes exposure differences
between orbits and leaves the fine surface detail.
usage: OM_WORK=<scratch> python3 echus_ctx_image.py"""
import os, json, numpy as np, rasterio, concurrent.futures as cf
from scipy.ndimage import gaussian_filter, map_coordinates, distance_transform_edt
from PIL import Image
from echus_common import *
N, CELL = 8192, 20.0; X0, Y0 = L2C[0] - 81920.0, L2C[1] - 81920.0      # texture covers the 40 m tile
good = sorted(json.load(open(E + "/work/ctx_good.json")), key=lambda o: -o["q"])
jobs = []; seen = set()
for o in good:                                                         # one orthoimage per CTX image, from its best pair
    for im in o["name"].split("__"):
        if im not in seen: seen.add(im); jobs.append((im, o["url"].rsplit("/", 1)[0] + "/" + im + ".ortho.tif", o["q"]))
print(len(jobs), "images from", len(good), "pairs")
def load(j):
    im, url, q = j; err = None
    for _ in range(4):
        try:
            with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="4", GDAL_HTTP_RETRY_DELAY="1"):
                with rasterio.open("/vsicurl/" + url) as ds:
                    b = ds.bounds
                    cx, cy = fwd_aeqd(np.array([b.bottom, b.bottom, b.top, b.top]) / d2m, np.array([b.left, b.right, b.left, b.right]) / d2m + 360)
                    if cx.max() < X0 or cx.min() > X0 + N * CELL or cy.max() < Y0 or cy.min() > Y0 + N * CELL: return j, None, b, "outside"
                    f = min(ds.overviews(1) or [1], key=lambda v: abs(v * ds.res[0] - CELL)) if ds.overviews(1) else 1
                    return j, ds.read(1, out_shape=(ds.height // f, ds.width // f)), b, ds.nodata
        except Exception as ex: err = ex
    return j, None, None, str(err)
acc = np.zeros((N, N), np.float32); wsum = np.zeros((N, N), np.float32); used = 0
with cf.ThreadPoolExecutor(2) as ex:
    for k0 in range(0, len(jobs), 4):                                  # small batches keep memory bounded
        for (im, url, q), a, b, nd in ex.map(load, jobs[k0:k0 + 4]):
            if a is None:
                if nd != "outside": print("skip", im, nd)
                continue
            ok = np.isfinite(a) & (a > 0.005) & (a != nd)
            if ok.sum() < 5000: continue
            H, W = a.shape; res = (b.right - b.left) / W; sg = 600.0 / res; fr = 1200.0 / res
            L = np.where(ok, np.log(np.maximum(a, 1e-3)), 0).astype(np.float32); w = ok.astype(np.float32)
            low = gaussian_filter(L, sg) / np.maximum(gaussian_filter(w, sg), 1e-3)
            det = np.where(ok, L - low, 0).astype(np.float32)             # log local contrast
            fe = np.minimum(distance_transform_edt(ok), fr).astype(np.float32) / fr
            wt = fe ** 4 * q ** 0.5                                       # q = (30 m / stereo MAD)^2
            cx, cy = fwd_aeqd(np.array([b.bottom, b.bottom, b.top, b.top]) / d2m, np.array([b.left, b.right, b.left, b.right]) / d2m + 360)
            i0 = max(int((cx.min() - X0) / CELL) - 2, 0); i1 = min(int((cx.max() - X0) / CELL) + 3, N)
            j0 = max(int((cy.min() - Y0) / CELL) - 2, 0); j1 = min(int((cy.max() - Y0) / CELL) + 3, N)
            if i1 <= i0 or j1 <= j0: continue
            for r0 in range(j0, j1, 1024):
                r1 = min(r0 + 1024, j1)
                XX, YY = np.meshgrid(X0 + (np.arange(i0, i1) + 0.5) * CELL, Y0 + (np.arange(r0, r1) + 0.5) * CELL)
                lat, lon = inv_aeqd(XX, YY)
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
np.save(E + "/work/ctx_img_cov.npy", cov)
img = np.clip(ratio * 0.5 * 255 + 0.5, 0, 255).astype(np.uint8)[::-1]        # stored as ratio/2, north up
Image.fromarray(img).save(OUT + "/c2.jpg", quality=88, optimize=True)
Image.fromarray(img[::8, ::8]).save(E + "/work/c2_small.png")
json.dump(dict(images=used, coverage=float(cov.mean())), open(OUT + "/meta_c2.json", "w"))
print(os.path.getsize(OUT + "/c2.jpg") / 1e6, "MB")
