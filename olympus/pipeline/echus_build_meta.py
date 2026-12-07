"""Assemble olympus/data-echus/: final height PNGs, photo layers and meta.json (same schema as data/meta.json).
Heights are re-quantised to steps no finer than the sources justify (1 m for the 200 m DEM and MOLA, whose
samples are whole metres; 0.25 m for the 40 m CTX level), which keeps the dataset small.
usage: OM_WORK=<scratch> python3 echus_build_meta.py"""
import os, json, shutil, numpy as np
from scipy.ndimage import map_coordinates
from PIL import Image
from echus_common import *
os.makedirs(DST, exist_ok=True)
ml = json.load(open(OUT + "/meta_levels.json")); lg = json.load(open(OUT + "/meta_lg.json")); c2 = json.load(open(OUT + "/meta_c2.json"))
levels = ml["levels"] + [lg]; STEP = {"l0": 1.0, "l1": 1.0, "l2": 0.25, "lg": 1.0}
for L in levels:
    name = L["file"][:-4]; h = np.load(f"{E}/work/{name}.npy"); step = STEP[name]
    hmin = float(np.floor(h.min())) - 1; q = np.round((h - hmin) / step); assert q.max() < 65536
    q = q.astype(np.uint16); rgb = np.zeros(h.shape + (3,), np.uint8); rgb[..., 0] = q >> 8; rgb[..., 1] = q & 255
    Image.fromarray(rgb).save(f"{DST}/{L['file']}", optimize=True)
    L.update(hmin=hmin, hstep=step, hmax=float(h.max()))
for f in ("cg.jpg", "c0.jpg", "c2.jpg"): shutil.copy(f"{OUT}/{f}", f"{DST}/{f}")

# ---------- the approach: due south across the chasma floor at 280.76 E, to the foot of the south wall
h2 = np.load(E + "/work/l2.npy"); m2 = levels[2]
def H(x, y): return map_coordinates(h2, [(np.asarray(y, float) - m2["y0"]) / m2["cell"], (np.asarray(x, float) - m2["x0"]) / m2["cell"]], order=1)
BX, AZ = 0.0, 180.0; a = np.radians(AZ); ds = 20.0; s = np.arange(-6000, 16000, ds)
z = H(BX + np.sin(a) * s, np.cos(a) * s); k = 10; k5 = 50
sl = np.degrees(np.arctan((z[k:] - z[:-k]) / (k * ds))); s5 = np.degrees(np.arctan((z[k5:] - z[:-k5]) / (k5 * ds)))
i = next(i for i in range(len(s5)) if sl[i] > 10 and s5[i] > 15) + k // 2          # foot: break of slope (10 deg over 200 m)
j = max(i for i in range(k, len(s)) if np.degrees(np.arctan((z[i] - z[i - k]) / (k * ds))) > 10) - k // 2   # rim: likewise
foot = (BX + np.sin(a) * s[i], np.cos(a) * s[i]); floor = float(np.median(z[(s > s[i] - 9000) & (s < s[i] - 1000)]))
track = dict(bx=float(round(foot[0])), by=float(round(foot[1])), az=AZ, footElev=int(round(z[i])), rimElev=int(round(z[j])), rimDist=int(round(s[j] - s[i])))
flat, flon = inv_aeqd(foot[0], foot[1]); rlat, rlon = inv_aeqd(BX + np.sin(a) * s[j], np.cos(a) * s[j])
print("track", track, "foot %.4f N %.4f E, rim %.4f N %.4f E, floor %.0f m, relief %.0f m, mean slope %.1f deg, plateau behind the rim %.0f m" % (
    flat, flon, rlat, rlon, floor, z[j] - z[i], np.degrees(np.arctan((z[j] - z[i]) / (s[j] - s[i]))), z[j:].max()))
ngood = len(json.load(open(E + "/work/ctx_good.json")))
meta = dict(R=R, lat0=LAT0, lon0=LON0, levels=levels, zref=float(round(floor / 10) * 10), hmax=max(L["hmax"] for L in levels),
    albedo=json.load(open(DST + "/../data/meta.json"))["albedo"],        # the Olympus dust reflectance (HRSC orbit 0143); photo ratios are relative to that dust
    track=track,
    sources=["MOLA MEGDR gridded topography, 128 and 16 px/deg (NASA/GSFC; Smith et al. 2001)",
             "HRSC+MOLA blended DEM v2, 200 m (USGS Astrogeology; Fergason et al. 2018)",
             "MRO CTX stereo DTMs and orthoimages, 20 m (NASA/JPL/MSSS; USGS Astrogeology Analysis Ready Data), %d pairs" % ngood,
             "Viking Orbiter global colour mosaic 925 m and MDIM 2.1 mosaic 232 m (USGS Astrogeology)",
             "Surface reflectance: Mars Express HRSC orbit 0143 colour channels (ESA/DLR/FU Berlin), measured on the Olympus Mons dust plain, scaled here by the Viking colour ratio"],
    ctxCoverage=ml["ctxCoverage"],
    photos=[dict(file="cg.jpg", x0=-2764800.0, y0=-2764800.0, size=5529600.0, strength=1.0),
            dict(file="c0.jpg", x0=L0C[0] - 409600.0, y0=L0C[1] - 409600.0, size=819200.0, strength=0.8, gray=True),
            dict(file="c2.jpg", x0=L2C[0] - 81920.0, y0=L2C[1] - 81920.0, size=163840.0, strength=1.25, gray=True)],
    ctxPhotoCoverage=c2["coverage"])
json.dump(meta, open(DST + "/meta.json", "w"), indent=1)
tot = 0
for f in sorted(os.listdir(DST)): sz = os.path.getsize(DST + "/" + f); tot += sz; print("%-10s %6.2f MB" % (f, sz / 1e6))
print("total %.1f MB" % (tot / 1e6))
