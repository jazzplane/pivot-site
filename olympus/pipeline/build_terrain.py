"""Clean + fill the CTX mosaic, reproject everything to a local azimuthal-equidistant grid, export height tiles."""
import numpy as np, json, sys
from scipy.ndimage import map_coordinates, gaussian_filter, median_filter, binary_erosion, zoom
from PIL import Image
S=os.environ.get("OM_WORK", "./work")
OUT=S+"/out"
R=3394000.0            # local planetary radius used for distances + curvature
LAT0,LON0=22.10,222.40 # projection origin
REQC=3396190.0; d2m=np.pi*REQC/180
res=0.003374120830641; lonW=214.00101561036936; latN=31.000123155411472
blend=np.load(S+"/data/blend/blend_om.npy").astype(np.float32)
mj=json.load(open(S+"/work/ctx_mos.json")); X0,Y1,P,W,H=mj['X0'],mj['Y1'],mj['P'],mj['W'],mj['H']

def inv_aeqd(x,y):
    rho=np.hypot(x,y); c=rho/R; la0=np.radians(LAT0)
    with np.errstate(invalid='ignore',divide='ignore'):
        lat=np.arcsin(np.cos(c)*np.sin(la0)+np.where(rho>0,y*np.sin(c)*np.cos(la0)/rho,0))
        lon=np.radians(LON0)+np.arctan2(x*np.sin(c),rho*np.cos(la0)*np.cos(c)-y*np.sin(la0)*np.sin(c))
    return np.degrees(lat),np.degrees(lon)
def blend_at(lat,lon,order=1):
    return map_coordinates(blend,[(latN-lat)/res-0.5,(lon-lonW)/res-0.5],order=order,mode='nearest')

# ---------- 1. clean + fill CTX mosaic (in its native equirectangular 20 m grid)
mos=np.load(S+"/work/ctx_mos.npy"); cnt=np.load(S+"/work/ctx_cnt.npy")
xs=X0+(np.arange(W)+0.5)*P; ys=Y1-(np.arange(H)+0.5)*P
ref=np.empty_like(mos)
for r0 in range(0,H,1024):
    LA,LO=np.meshgrid(ys[r0:r0+1024]/d2m,xs/d2m+360,indexing='ij'); ref[r0:r0+1024]=blend_at(LA,LO,order=3)
D=mos-ref; valid=np.isfinite(D)
# robust local reference of D on a 160 m grid (median over ~1.4 km)
k=8; Hc,Wc=H//k,W//k
Dc=D[:Hc*k,:Wc*k].reshape(Hc,k,Wc,k)
with np.errstate(all='ignore'): Dm=np.nanmedian(Dc,axis=(1,3))
filled=np.where(np.isfinite(Dm),Dm,0); wgt=np.isfinite(Dm).astype(np.float32)
sm=gaussian_filter(filled*wgt,4)/np.maximum(gaussian_filter(wgt,4),1e-3)
Dmed=median_filter(np.where(np.isfinite(Dm),Dm,sm),size=9)
Dl=zoom(Dmed,k,order=1)[:H,:W]; Dl=np.pad(Dl,((0,H-Dl.shape[0]),(0,W-Dl.shape[1])),mode='edge')
out=valid&(np.abs(D-Dl)>np.where(cnt<=2,70,160))
print("outliers removed: %.3f%%"%(100*out.sum()/valid.sum()))
valid&=~out
low=valid&(cnt<=1); valid&=~(low&~binary_erosion(valid,iterations=10))   # trim ragged single-DEM edges
D[~valid]=np.nan
# fill holes: multi-scale normalised convolution of the difference field
acc=np.where(valid,D,0).astype(np.float32); w=valid.astype(np.float32); fill=np.zeros_like(acc); fw=np.zeros_like(acc)
for sig in (6,25,100,400):
    a=gaussian_filter(acc,sig,truncate=3); b=gaussian_filter(w,sig,truncate=3)
    need=fw<0.5; ok=need&(b>0.02)
    fill[ok]=a[ok]/b[ok]; fw[ok]=1
# soft transition from data into fill
soft=np.clip(gaussian_filter(w,3)*2-1,0,1)
ctx=ref+np.where(valid,D,fill)*1.0
ctx=np.where(valid,soft*ctx+(1-soft)*(ref+fill),ref+fill).astype(np.float32)
print("ctx filled: valid %.1f%%  range %.0f..%.0f"%(100*valid.mean(),ctx.min(),ctx.max()))
np.save(S+"/work/ctx_valid.npy",valid)
del mos,ref,D,acc,fill,fw,a,b

def ctx_at(lat,lon):
    px=((lon-360)*d2m-X0)/P-0.5; py=(Y1-lat*d2m)/P-0.5
    v=map_coordinates(ctx,[py,px],order=1,mode='nearest')
    inside=(px>4)&(px<W-5)&(py>4)&(py<H-5)
    return v,inside

# ---------- 2. levels in the local frame
def make_level(name,N,cell,cx,cy,src):
    x=cx+(np.arange(N)-(N-1)/2)*cell; y=cy+(np.arange(N)-(N-1)/2)*cell
    h=np.zeros((N,N),np.float32); cov=np.zeros((N,N),np.float32)
    sub=[(-0.25,-0.25),(0.25,-0.25),(-0.25,0.25),(0.25,0.25)]
    for r0 in range(0,N,512):
        acc=0; ins=1
        for dx,dy in sub:
            XX,YY=np.meshgrid(x+dx*cell,y[r0:r0+512]+dy*cell)
            la,lo=inv_aeqd(XX,YY)
            if src=='ctx':
                v,i=ctx_at(la,lo); vb=blend_at(la,lo,order=1); v=np.where(i,v,vb); ins=ins*i
            else: v=blend_at(la,lo,order=1)
            acc=acc+v
        h[r0:r0+512]=acc/4; cov[r0:r0+512]=ins
    hmin=float(np.floor(h.min()))-1; hstep=(float(h.max())+1-hmin)/65535.0
    q=np.round((h-hmin)/hstep).astype(np.uint16)
    rgb=np.zeros((N,N,3),np.uint8); rgb[...,0]=q>>8; rgb[...,1]=q&255
    Image.fromarray(rgb).save(f"{OUT}/{name}.png",optimize=True)
    np.save(f"{S}/work/{name}.npy",h)
    return dict(file=name+".png",n=N,cell=cell,x0=float(x[0]),y0=float(y[0]),hmin=hmin,hstep=hstep,hmax=float(h.max()))
L=[make_level("l0",2048,400.0,130e3,-130e3,'blend'),
   make_level("l1",2048,200.0,0,0,'blend'),
   make_level("l2",4096,40.0,0,0,'ctx')]
meta=dict(R=R,lat0=LAT0,lon0=LON0,levels=L)
json.dump(meta,open(OUT+"/meta_levels.json","w"),indent=1)
import os
for l in L: print(l['file'],l['n'],l['cell'],"hmin %.0f hmax %.0f step %.3f"%(l['hmin'],l['hmax'],l['hstep']),os.path.getsize(f"{OUT}/{l['file']}")/1e6,"MB")
