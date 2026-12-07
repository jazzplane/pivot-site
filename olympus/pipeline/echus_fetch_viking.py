"""Fetch the Viking Orbiter colour mosaics (USGS Astrogeology) by HTTP byte ranges (adapted from fetch_viking.py):
the 232 m MDIM 2.1 colour mosaic around Echus Chasma, and the hemisphere around it from the 925 m global colour mosaic.
usage: OM_WORK=<scratch> python3 echus_fetch_viking.py"""
import os, sys, numpy as np, rasterio, subprocess, concurrent.futures as cf
S = os.environ.get("OM_WORK", "./work"); out = S + "/echus/data/viking"
B = "https://asc-pds-services.s3.us-west-2.amazonaws.com/mosaic/"
def grab(name, lat0, lat1, lon0, lon1, tag):
    U = B + name
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"):
        with rasterio.open("/vsicurl/" + U) as ds:
            W, H, res = ds.width, ds.height, 360.0 / ds.width
            offs = [int(ds.get_tag_item(f"BLOCK_OFFSET_0_{r}", "TIFF", bidx=b)) for b in (1, 2, 3) for r in (0, 1)]
            assert offs[1] - offs[0] == W, offs
            base = [offs[0], offs[2], offs[4]]
            lon_w = ds.transform.c / (np.pi * 3396190 / 180)
    r0 = int((90 - lat1) / res); r1 = int(np.ceil((90 - lat0) / res))
    c0 = int((lon0 - lon_w) / res) % W; c1 = c0 + int(np.ceil((lon1 - lon0) / res))
    full = c1 - c0 >= W
    if full: c0, c1 = 0, W
    assert c1 <= W, "region wraps the mosaic edge"
    a = np.zeros((3, r1 - r0, c1 - c0), np.uint8); CH = 512
    def get(job):
        b, lo = job; hi = min(lo + CH, r1 - r0)
        s = base[b] + (r0 + lo) * W; e = base[b] + (r0 + hi) * W - 1
        for _ in range(5):
            p = subprocess.run(["curl", "-sS", "--fail", "-m", "900", "-r", f"{s}-{e}", U], capture_output=True)
            if p.returncode == 0 and len(p.stdout) == (hi - lo) * W: break
        else: raise RuntimeError(p.stderr)
        return b, lo, hi, np.frombuffer(p.stdout, np.uint8).reshape(hi - lo, W)[:, c0:c1].copy()
    with cf.ThreadPoolExecutor(4) as ex:
        for b, lo, hi, blk in ex.map(get, [(b, lo) for b in range(3) for lo in range(0, r1 - r0, CH)]): a[b, lo:hi] = blk
    np.save(f"{out}/{tag}.npy", a)
    open(f"{out}/{tag}.txt", "w").write(f"res_deg={res}\nlat_north={90 - r0 * res}\nlon_west={lon_w + c0 * res}\n")
    print(tag, a.shape, a.mean(axis=(1, 2)), "lon_w", lon_w + c0 * res, "lat_n", 90 - r0 * res)
os.makedirs(out, exist_ok=True)
grab("Mars_Viking_MDIM21_ClrMosaic_global_232m.tif", -7.5, 8.5, 273.0 - 360, 288.5 - 360, "vik232")
grab("Mars_Viking_ClrMosaic_global_925m.tif", -50.0, 48.0, 208.0 - 360, 354.0 - 360, "vik925")
