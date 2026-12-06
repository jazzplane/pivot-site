import os
import re,subprocess,json,concurrent.futures as cf, rasterio, numpy as np
S=os.environ.get("OM_WORK", "./work")
B="https://astrogeo-ard.s3-us-west-2.amazonaws.com"
items=[]
for coll in ("usgs","usgs_v2"):
    for p in open(f"{S}/data/ctx/list_{coll}.txt").read().split("\n"):
        m=re.findall(r'_(\d\d)N(\d\d\d)W',p)
        if len(m)==2 and all(18<=int(a)<=25 and 135<=int(b)<=140 for a,b in m):
            name=p.rstrip('/').split('/')[-1]
            items.append((coll,name,f"{B}/{p}{name}-DEM-geoid-adj.tif",f"{B}/{p}qa_metrics.txt"))
print(len(items))
def info(it):
    coll,name,url,qa=it
    try:
        with rasterio.open("/vsicurl/"+url) as ds:
            r=dict(coll=coll,name=name,url=url,crs=ds.crs.to_proj4(),bounds=list(ds.bounds),res=ds.res,shape=ds.shape,nodata=ds.nodata,dtype=ds.dtypes[0],tiled=ds.profile.get('tiled'),compress=ds.profile.get('compress'))
        q=subprocess.run(["curl","-sS","-m","30",qa],capture_output=True,text=True).stdout
        r['qa']=q[:600]
        return r
    except Exception as e:
        return dict(coll=coll,name=name,url=url,err=str(e))
with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",GDAL_HTTP_MAX_RETRY="4",GDAL_HTTP_RETRY_DELAY="1"):
    with cf.ThreadPoolExecutor(16) as ex: out=list(ex.map(info,items))
json.dump(out,open(S+"/data/ctx/index.json","w"),indent=1)
errs=[o for o in out if 'err' in o]; print("errors",len(errs), errs[:2])
ok=[o for o in out if 'err' not in o]
print(ok[0]); print(ok[-1])
print(set(o['crs'] for o in ok)); print(set(tuple(np.round(o['res'],2)) for o in ok))
