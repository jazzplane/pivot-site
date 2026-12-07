"""Shared helpers for the HiRISE / shape-from-shading detail levels."""
import json, numpy as np
from scipy.ndimage import map_coordinates, gaussian_filter as G
S = "/tmp/claude-0/s/377952715676/scratchpad"
R, LAT0, LON0, REQC = 3394000.0, 22.10, 222.40, 3396190.0
la0, lo0 = np.radians(LAT0), np.radians(LON0)
def inv(x, y):
    rho = np.hypot(x, y); c = rho / R
    lat = np.arcsin(np.cos(c) * np.sin(la0) + y * np.sin(c) * np.cos(la0) / np.maximum(rho, 1e-9))
    lon = lo0 + np.arctan2(x * np.sin(c), rho * np.cos(la0) * np.cos(c) - y * np.sin(la0) * np.sin(c))
    return lat, lon                                           # radians
def grid(x0, y0, n, cell, m=None):
    """Map coordinates of cell centres; row 0 = south."""
    x = x0 + cell * np.arange(n); y = y0 + cell * np.arange(m or n)
    return np.meshgrid(x, y)
STRIPS = json.load(open(S + "/data/hirise/strips.json"))
def strip_to_grid(name, X, Y, f=4, shift=(0.0, 0.0), order=1, pre=0.0):
    """Resample a HiRISE strip (equirectangular, lat_ts 0) onto map points X, Y. 0 where no data."""
    s = STRIPS[name]; a = np.load(f"{S}/data/hirise/{name}_f{f}.npy", mmap_mode="r")
    lat, lon = inv(X - shift[0], Y - shift[1]); lon = (lon + np.pi) % (2 * np.pi) - np.pi
    px = (REQC * lon - s["bounds"][0]) / s["res"] - 0.5; py = (s["bounds"][3] - REQC * lat) / s["res"] - 0.5
    r0, r1 = int(max(py.min() - 8, 0)), int(min(py.max() + 8, a.shape[0])); c0, c1 = int(max(px.min() - 8, 0)), int(min(px.max() + 8, a.shape[1]))
    if r1 <= r0 or c1 <= c0: return np.zeros(X.shape, np.float32)
    sub = np.asarray(a[r0:r1, c0:c1], np.float32); ok = (sub > 0).astype(np.float32)
    if pre > 0: sub = G(sub, pre); ok = G(ok, pre)
    v = map_coordinates(sub, [py - r0, px - c0], order=order, mode="constant", cval=0.0)
    w = map_coordinates(ok, [py - r0, px - c0], order=1, mode="constant", cval=0.0)
    return np.where(w > 0.999, v / np.maximum(w, 1e-6) if pre > 0 else v, 0.0).astype(np.float32)
def level(i):
    m = json.load(open("/home/user/pivot-site/olympus/data/meta.json"))["levels"][i]; return m
def sample_grid(a, x0, y0, cell, X, Y, order=3):
    return map_coordinates(a, [(Y - y0) / cell, (X - x0) / cell], order=order, mode="nearest").astype(np.float32)
def c2_ratio():
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    c = np.asarray(Image.open("/home/user/pivot-site/olympus/data/c2.jpg").convert("L"), np.float32) / 255 * 2
    return c[::-1]                                            # 8192^2, 20 m, south-up, centres at -81910 + 20 i
def lcontrast(img, sig_px, mask=None):
    """image / its own blur - 1, ignoring pixels outside the mask."""
    m = (img > 0).astype(np.float32) if mask is None else mask.astype(np.float32)
    b = G(img * m, sig_px) / np.maximum(G(m, sig_px), 1e-3)
    return np.where(m > 0, img / np.maximum(b, 1e-6) - 1, 0).astype(np.float32), m
