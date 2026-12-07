"""Stack the CTX stereo DTMs around the south end of Echus Chasma on a 20 m equirectangular grid
(adapted from ctx_mosaic.py): per-DEM bias against the 200 m DEM removed, per-pixel median, then
quality-weighted mean of the values within 3 MAD.
usage: OM_WORK=<scratch> python3 echus_ctx_mosaic.py"""
import json,numpy as np,rasterio,os,sys,multiprocessing as mp
from rasterio.windows import Window
from scipy.ndimage import map_coordinates, distance_transform_edt
S=os.environ.get("OM_WORK", "./work"); E=S+"/echus"
R=3396190.0; d2m=np.pi*R/180
LON0,LON1,LAT0,LAT1=279.1,282.1,-2.0,1.1
P=20.0
snap=lambda v: np.floor((v-10)/P)*P+10
X0=snap((LON0-360)*d2m); X1=snap((LON1-360)*d2m); Y0=snap(LAT0*d2m); Y1=snap(LAT1*d2m)
W=int((X1-X0)/P); H=int((Y1-Y0)/P)
res=0.003374120830641; lonW=270.00129903651805; latN=9.999595105501896
_blend=None
def ref_at(xs,ys):
    """blend DEM (200 m) sampled bilinearly at eqc x (1d), y (1d) -> 2d"""
    global _blend
    if _blend is None: _blend=np.load(E+"/data/blend_ec.npy",mmap_mode='r')
    lon=xs/d2m+360; lat=ys/d2m
    px=(lon-lonW)/res-0.5; py=(latN-lat)/res-0.5
    r0=int(py.min())-2; r1=int(py.max())+3; c0=int(px.min())-2; c1=int(px.max())+3
    sub=np.asarray(_blend[r0:r1,c0:c1],dtype=np.float32)
    PY,PX=np.meshgrid(py-r0,px-c0,indexing='ij')
    return map_coordinates(sub,[PY,PX],order=1,mode='nearest')
sel=json.load(open(E+"/data/ctx_selected.json"))
def fn(o): return f"{E}/data/ctx/dem/{o['coll']}__{o['name']}.tif"
def stats(o):
    try:
        with rasterio.open(fn(o)) as ds:
            a=ds.read(1)[::8,::8]; l,b,r,t=ds.bounds
        h,w=a.shape
        xs=l+(np.arange(w)*8+0.5)*P; ys=t-(np.arange(h)*8+0.5)*P
        ref=ref_at(xs,ys); v=(a>-30000)&np.isfinite(a)
        if v.sum()<500: return dict(name=o['name'],coll=o['coll'],n=int(v.sum()),bias=0,mad=1e9)
        gy,gx=np.gradient(ref,160.0); flat=v&(np.hypot(gx,gy)<0.08)
        use=flat if flat.sum()>500 else v
        d=(a-ref)[use]; bias=float(np.median(d)); mad=float(np.median(np.abs(d-bias))*1.4826)
        # tilt check
        return dict(name=o['name'],coll=o['coll'],n=int(v.sum()),bias=bias,mad=mad,p95=float(np.percentile(np.abs(d-bias),95)))
    except Exception as e:
        return dict(name=o['name'],coll=o['coll'],n=0,bias=0,mad=1e9,err=str(e))
T=1024; PAD=60
def tile(args):
    ty,tx,good=args
    x0=X0+tx*P; y1=Y1-ty*P; tw=min(T,W-tx); th=min(T,H-ty)
    vals=[];wts=[]
    for o in good:
        l,b,r,t=o['bounds']
        if r<=x0 or l>=x0+tw*P or t<=y1-th*P or b>=y1: continue
        with rasterio.open(fn(o)) as ds:
            col=int(round((x0-l)/P))-PAD; row=int(round((t-y1)/P))-PAD
            a=ds.read(1,window=Window(col,row,tw+2*PAD,th+2*PAD),boundless=True,fill_value=-32767)
        v=(a>-30000)&np.isfinite(a)
        if v[PAD:-PAD,PAD:-PAD].sum()==0: continue
        d=distance_transform_edt(v); w=np.clip(d/PAD,0,1)**2*o['q']
        vals.append(np.where(v,a-o['bias'],np.nan)[PAD:-PAD,PAD:-PAD].astype(np.float32)); wts.append(w[PAD:-PAD,PAD:-PAD].astype(np.float32))
    if not vals: return ty,tx,None,None,None
    V=np.stack(vals); Wt=np.stack(wts)
    with np.errstate(all='ignore'):
        med=np.nanmedian(V,0)
        dev=np.abs(V-med); mad=np.nanmedian(dev,0)*1.4826
        ok=np.isfinite(V)&(dev<=np.maximum(3*mad,12.0)[None])
        Wt=np.where(ok,Wt,0)+np.where(ok,1e-4,0)
        out=np.nansum(np.where(ok,V,0)*Wt,0)/np.maximum(Wt.sum(0),1e-12)
    cnt=ok.sum(0).astype(np.uint8); out[cnt==0]=np.nan
    return ty,tx,out.astype(np.float32),cnt,np.where(cnt>1,mad,0).astype(np.float32)
if __name__=="__main__":
    print("grid",W,H,X0,Y1)
    with mp.Pool(2) as pool: st=pool.map(stats,sel)
    json.dump(st,open(E+"/work/ctx_stats.json","w"),indent=1)
    b=np.array([s['bias'] for s in st]); m=np.array([s['mad'] for s in st])
    print("bias pct",np.percentile(b,[5,25,50,75,95]),"mad pct",np.percentile(m,[5,25,50,75,95,99]))
    good=[]
    for o,s in zip(sel,st):
        if s['n']>3000 and s['mad']<130 and abs(s['bias'])<300: o=dict(o); o['bias']=s['bias']; o['q']=(30.0/max(s['mad'],15.0))**2; good.append(o)
    print("good",len(good),"of",len(sel))
    json.dump([dict(name=o['name'],coll=o['coll'],url=o['url'],bias=o['bias'],q=o['q']) for o in good],open(E+"/work/ctx_good.json","w"),indent=1)
    mos=np.full((H,W),np.nan,np.float32); cnt=np.zeros((H,W),np.uint8); sig=np.zeros((H,W),np.float32)
    jobs=[(ty,tx,good) for ty in range(0,H,T) for tx in range(0,W,T)]
    with mp.Pool(2) as pool:
        for i,(ty,tx,o,c,sg) in enumerate(pool.imap_unordered(tile,jobs)):
            if o is not None:
                mos[ty:ty+o.shape[0],tx:tx+o.shape[1]]=o; cnt[ty:ty+o.shape[0],tx:tx+o.shape[1]]=c; sig[ty:ty+o.shape[0],tx:tx+o.shape[1]]=sg
            pass
    np.save(E+"/work/ctx_mos.npy",mos); np.save(E+"/work/ctx_cnt.npy",cnt); np.save(E+"/work/ctx_sig.npy",sig)
    json.dump(dict(X0=X0,Y1=Y1,P=P,W=W,H=H),open(E+"/work/ctx_mos.json","w"))
    print("\nvalid frac",np.isfinite(mos).mean(),"count med",np.median(cnt[cnt>0]),"sigma med",np.median(sig[cnt>1]))
