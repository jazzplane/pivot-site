"""Index the USGS CTX stereo DTMs around the south end of Echus Chasma (adapted from ctx_index.py).
Reads each candidate's GeoTIFF header and qa_metrics, keeps those that overlap the 40 m tile.
usage: OM_WORK=<scratch> python3 echus_ctx_index.py  -> <scratch>/echus/data/ctx_index.json, ctx_selected.json"""
import os, re, subprocess, json, concurrent.futures as cf, rasterio, numpy as np
S = os.environ.get("OM_WORK", "./work"); E = S + "/echus"
B = "https://astrogeo-ard.s3-us-west-2.amazonaws.com"
d2m = np.pi * 3396190.0 / 180
BOX = (279.05, 282.15, -2.05, 1.15)          # lon0, lon1, lat0, lat1: a little larger than the 164 km tile
def sgn(v, h): return -int(v) if h == "S" else int(v)
items = []
for coll in ("usgs", "usgs_v2"):
    for p in open(f"{S}/data/ctx/list_{coll}.txt").read().split("\n"):
        m = re.findall(r"_(\d\d)([NS])(\d\d\d)W", p)
        if len(m) == 2 and all(-6 <= sgn(a, h) <= 5 and 76 <= int(b) <= 83 for a, h, b in m):
            name = p.rstrip("/").split("/")[-1]
            items.append((coll, name, f"{B}/{p}{name}-DEM-geoid-adj.tif", f"{B}/{p}qa_metrics.txt"))
print(len(items), "candidates")
def info(it):
    coll, name, url, qa = it
    try:
        with rasterio.open("/vsicurl/" + url) as ds:
            r = dict(coll=coll, name=name, url=url, crs=ds.crs.to_proj4(), bounds=list(ds.bounds), res=ds.res, shape=ds.shape,
                     nodata=ds.nodata, dtype=ds.dtypes[0])
        l, b, rr, t = r["bounds"]
        r["ll"] = [l / d2m + 360, rr / d2m + 360, b / d2m, t / d2m]
        if r["ll"][1] > BOX[0] and r["ll"][0] < BOX[1] and r["ll"][3] > BOX[2] and r["ll"][2] < BOX[3]:
            r["qa"] = subprocess.run(["curl", "-sS", "-m", "30", qa], capture_output=True, text=True).stdout[:600]
        return r
    except Exception as e:
        return dict(coll=coll, name=name, url=url, err=str(e))
with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="4", GDAL_HTTP_RETRY_DELAY="1"):
    with cf.ThreadPoolExecutor(8) as ex: out = list(ex.map(info, items))
json.dump(out, open(E + "/data/ctx_index.json", "w"), indent=1)
errs = [o for o in out if "err" in o]; print("errors", len(errs), errs[:2])
ok = [o for o in out if "err" not in o]
print(set(o["crs"] for o in ok), set(tuple(np.round(o["res"], 2)) for o in ok))
sel = [o for o in ok if "qa" in o]
json.dump(sel, open(E + "/data/ctx_selected.json", "w"), indent=1)
print(len(sel), "overlap the tile;", sum(o["shape"][0] * o["shape"][1] for o in sel) * 4 / 1e9, "GB as float32")
