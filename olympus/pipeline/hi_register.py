"""Register the (uncontrolled) HiRISE strips to the controlled CTX mosaic by cross-correlation at 20 m."""
import json, numpy as np
from hi_common import *
from scipy.signal import fftconvolve
c2 = c2_ratio(); out = {}
for name in STRIPS:
    s = STRIPS[name]; lat = (s["bounds"][1] + s["bounds"][3]) / 2 / REQC; lon = (s["bounds"][0] + s["bounds"][2]) / 2 / REQC
    # centre of the strip in map coords (forward projection)
    dl = lon - lo0 + 2 * np.pi; cc = np.sin(la0) * np.sin(lat) + np.cos(la0) * np.cos(lat) * np.cos(dl); c = np.arccos(cc); k = c / np.sin(c) * R
    cx, cy = k * np.cos(lat) * np.sin(dl), k * (np.cos(la0) * np.sin(lat) - np.sin(la0) * np.cos(lat) * np.cos(dl))
    n = 1024; cell = 20.0; x0 = np.round(cx / 20) * 20 - n * 10 + 10; y0 = np.round(cy / 20) * 20 - n * 10 + 10
    X, Y = grid(x0, y0, n, cell); f = 4
    h = strip_to_grid(name, X, Y, f, pre=20.0 / s["res"] / 2.5)
    ch, m = lcontrast(h, 8); ch = G(ch, 1.0) * m
    i0 = int(round((x0 + 81910) / 20)); j0 = int(round((y0 + 81910) / 20)); cc2 = c2[j0:j0 + n, i0:i0 + n] - 1
    cc2 = (cc2 - G(cc2, 8)) * m; ch = (ch - G(ch, 8)) * m
    xc = fftconvolve(cc2, ch[::-1, ::-1], mode="same"); j, i = np.unravel_index(np.argmax(xc), xc.shape)
    def sub(v): return 0.5 * (v[0] - v[2]) / (v[0] - 2 * v[1] + v[2])
    dy = j - n // 2 + sub(xc[j - 1:j + 2, i]); dx = i - n // 2 + sub(xc[j, i - 1:i + 2])
    pk = xc[j, i] / np.sqrt((cc2 ** 2).sum() * (ch ** 2).sum())
    out[name] = dict(centre=[float(cx), float(cy)], shift=[float(dx * 20), float(dy * 20)], corr=float(pk), cover=float(m.mean()))
    print(name, [round(cx), round(cy)], "shift m", round(dx * 20, 1), round(dy * 20, 1), "corr", round(float(pk), 3), "cover", round(float(m.mean()), 2), flush=True)
json.dump(out, open(S + "/data/hirise/register.json", "w"))
