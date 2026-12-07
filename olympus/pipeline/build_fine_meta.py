"""Register the fine levels in meta.json and cut the repeating sample of real fine relief for the rest of the plain."""
import json, numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter as G
S = "/tmp/claude-0/s/377952715676/scratchpad"; OUT = "/home/user/pivot-site/olympus/data"
meta = json.load(open(OUT + "/meta.json"))
meta["levels"] = [l for l in meta["levels"] if l["file"] not in ("l3.png", "l4.png")]
meta["photos"] = [p for p in meta["photos"] if p["file"] not in ("c3.jpg", "c4.jpg")]
hi = {}
for k in ("l3", "l4"):
    m = json.load(open(f"{S}/work/hi/{k}_meta.json")); meta["levels"].append(m["level"]); meta["photos"].append(m["photo"]); hi[k] = dict(strips=m["strips"], hiriseCoverage=m["hiriseCoverage"])
for p in meta["photos"]:
    if Image.open(f"{OUT}/{p['file']}").mode == "L": p["gray"] = True
meta["fine"] = hi
# approach line: heading 190 deg across the northern plain to the foot of the north scarp, ending beside the cliff bands
meta["track"] = dict(bx=72170.0, by=72340.0, az=190.0, footElev=-1170, rimElev=7222, rimDist=20400)
# a 2 km sample of the relief recovered from HiRISE on the plain, made periodic, for the plain outside the HiRISE strips
z = np.load(S + "/work/hi/l4.npy"); b = np.load(S + "/work/hi/l4_base.npy"); d = z - G(z, 10.0)     # relief below ~125 m wavelength
cov = np.load(S + "/work/hi/c4_cov.npy")                                                           # 1024^2 mask (south-up), 8 m
n, mg = 1024, 128; best = None
for r0 in range(200, 4096 - n - mg - 200, 100):
    for c0 in range(200, 4096 - n - mg - 200, 100):
        if cov[r0 // 4:(r0 + n + mg) // 4, c0 // 4:(c0 + n + mg) // 4].min() < 1: continue
        t = d[r0:r0 + n + mg, c0:c0 + n + mg]; s = abs(t.std() - np.median(np.abs(d)) * 1.48)
        if best is None or s < best[0]: best = (s, r0, c0)
_, r0, c0 = best; t = d[r0:r0 + n + mg, c0:c0 + n + mg].copy(); w = np.linspace(0, 1, mg, dtype=np.float32); w = w * w * (3 - 2 * w)
t[:mg] = t[:mg] * w[:, None] + t[n:n + mg] * (1 - w[:, None]); t = t[:n]
t[:, :mg] = t[:, :mg] * w[None] + t[:, n:n + mg] * (1 - w[None]); t = t[:, :n]; t -= t.mean()
hmin = float(t.min()) - 0.01; hstep = (float(t.max()) + 0.01 - hmin) / 65535.0
q = np.round((t - hmin) / hstep).astype(np.uint16); rgb = np.zeros((n, n, 3), np.uint8); rgb[..., 0] = q >> 8; rgb[..., 1] = q & 255
Image.fromarray(rgb).save(OUT + "/ld.png", optimize=True)
meta["detail"] = dict(file="ld.png", n=n, cell=2.0, hmin=hmin, hstep=hstep, rms=float(t.std()), origin=[r0, c0])
json.dump(meta, open(OUT + "/meta.json", "w"), indent=1)
print([l["file"] for l in meta["levels"]], [(p["file"], p.get("gray")) for p in meta["photos"]], meta["detail"])
