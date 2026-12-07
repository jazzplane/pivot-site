"""Shared constants and map projection for the Echus Chasma dataset (data-echus/).
The grid is azimuthal-equidistant about the foot of the south wall of the chasma, where CTX stereo
and a HiRISE terrain model cover the tallest well-observed face."""
import os, numpy as np
from scipy.ndimage import map_coordinates
S = os.environ.get("OM_WORK", "./work"); E = S + "/echus"; OUT = E + "/out"
DST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data-echus")
R = 3396000.0                       # local areoid radius, used for distances and curvature
LAT0, LON0 = -0.85, 280.76          # projection origin: foot of the south wall
REQC = 3396190.0; d2m = np.pi * REQC / 180      # the equirectangular source grids use this sphere
# HRSC+MOLA blend window written by echus_fetch_blend.py
BRES = 0.003374120830641; BLONW = 270.00129903651805; BLATN = 9.999595105501896
L2C = (0.0, 20000.0)                # centre of the 40 m tile and of the CTX photo layer (map metres)
L0C = (0.0, 80000.0)                # centre of the 400 m level and of the regional tone layer
la0, lo0 = np.radians(LAT0), np.radians(LON0)
def inv_aeqd(x, y):
    rho = np.hypot(x, y); c = rho / R
    lat = np.arcsin(np.clip(np.cos(c) * np.sin(la0) + y * np.sin(c) * np.cos(la0) / np.maximum(rho, 1e-9), -1, 1))
    lon = lo0 + np.arctan2(x * np.sin(c), rho * np.cos(la0) * np.cos(c) - y * np.sin(la0) * np.sin(c))
    return np.degrees(lat), np.degrees(lon)
def fwd_aeqd(lat, lon):
    la, dl = np.radians(lat), np.radians(lon) - lo0
    cc = np.sin(la0) * np.sin(la) + np.cos(la0) * np.cos(la) * np.cos(dl); c = np.arccos(np.clip(cc, -1, 1))
    k = np.where(c > 1e-9, c / np.sin(np.maximum(c, 1e-9)), 1.0) * R
    return k * np.cos(la) * np.sin(dl), k * (np.cos(la0) * np.sin(la) - np.sin(la0) * np.cos(la) * np.cos(dl))
_blend = None
def blend():
    global _blend
    if _blend is None: _blend = np.load(E + "/data/blend_ec.npy").astype(np.float32)
    return _blend
def blend_at(lat, lon, order=1):
    return map_coordinates(blend(), [(BLATN - lat) / BRES - 0.5, (lon - BLONW) / BRES - 0.5], order=order, mode="nearest")
def save_height(h, path):
    """16-bit height PNG: red = high byte, green = low byte, row 0 = south"""
    from PIL import Image
    hmin = float(np.floor(h.min())) - 1; hstep = (float(h.max()) + 1 - hmin) / 65535.0
    q = np.round((h - hmin) / hstep).astype(np.uint16)
    rgb = np.zeros(h.shape + (3,), np.uint8); rgb[..., 0] = q >> 8; rgb[..., 1] = q & 255
    Image.fromarray(rgb).save(path, optimize=True)
    return hmin, hstep, float(h.max())
