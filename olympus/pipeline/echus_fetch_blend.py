"""Range-read the Echus Chasma window of the global HRSC+MOLA 200 m DEM (adapted from fetch_blend.py).
usage: OM_WORK=<scratch> python3 echus_fetch_blend.py   -> <scratch>/echus/data/blend_ec.npy (+ .txt georeference)"""
import os, numpy as np, rasterio, subprocess, concurrent.futures as cf
S = os.environ.get("OM_WORK", "./work"); E = S + "/echus"; os.makedirs(E + "/data", exist_ok=True)
U = "https://asc-pds-services.s3.us-west-2.amazonaws.com/mosaic/Mars/HRSC_MOLA_Blend/Mars_HRSC_MOLA_BlendDEM_Global_200mp_v2.tif"
out = E + "/data/blend_ec.npy"
LON0, LON1, LAT0, LAT1 = 270 - 360, 288 - 360, -8, 10
with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"):
    with rasterio.open("/vsicurl/" + U) as ds:
        res = ds.transform.a
        c0 = int(round((LON0 + 180) / res)); c1 = int(round((LON1 + 180) / res))
        r0 = int(round((90 - LAT1) / res)); r1 = int(round((90 - LAT0) / res))
        offs = [int(ds.get_tag_item(f"BLOCK_OFFSET_0_{r}", "TIFF", bidx=1)) for r in (0, 1, r0, r0 + 1, r1)]
        W = ds.width
        assert offs[1] - offs[0] == W * 2 and offs[3] - offs[2] == W * 2 and offs[2] - offs[0] == r0 * W * 2
        base = offs[0]
        chk = ds.read(1, window=((r0, r0 + 1), (c0, c0 + 8)))      # byte-order check through GDAL
nrows = r1 - r0; ncols = c1 - c0
a = np.zeros((nrows, ncols), np.int16); CH = 256
def get(k):
    lo = k; hi = min(k + CH, nrows)
    s = base + (r0 + lo) * W * 2; e = base + (r0 + hi) * W * 2 - 1
    for attempt in range(5):
        p = subprocess.run(["curl", "-sS", "--fail", "-m", "900", "-r", f"{s}-{e}", U], capture_output=True)
        if p.returncode == 0 and len(p.stdout) == (hi - lo) * W * 2: break
    else: raise RuntimeError(p.stderr)
    return lo, hi, np.frombuffer(p.stdout, dtype="<i2").reshape(hi - lo, W)[:, c0:c1].copy()
with cf.ThreadPoolExecutor(4) as ex:
    for lo, hi, blk in ex.map(get, range(0, nrows, CH)):
        a[lo:hi] = blk; print(lo, end=" ", flush=True)
print("\ncheck", chk, a[0, :8])
if not (chk == a[0, :8]).all():
    a = a.byteswap(); print("swapped", a[0, :8])
print(a.shape, a.min(), a.max())
np.save(out, a)
open(out + ".txt", "w").write(f"res_deg={res}\nc0={c0}\nr0={r0}\nlon_west={-180 + c0 * res + 360}\nlat_north={90 - r0 * res}\n")
