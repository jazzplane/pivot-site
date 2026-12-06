import os
"""Clean the CTX mosaic, fill gaps smoothly from the 200 m DEM, export the 40 m scarp tile."""
import numpy as np, json, shutil
from scipy.ndimage import map_coordinates, gaussian_filter, median_filter, binary_erosion, binary_dilation, zoom, label, distance_transform_edt
from PIL import Image
S=os.environ.get("OM_WORK", "./work"); OUT=S+"/out"; DST="../data"
meta=json.load(open(OUT+"/meta.json")); R=meta['R']; LAT0,LON0=meta['lat0'],meta['lon0']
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
mos=np.load(S+"/work/ctx_mos.npy"); cnt=np.load(S+"/work/ctx_cnt.npy")
xs=X0+(np.arange(W)+0.5)*P; ys=Y1-(np.arange(H)+0.5)*P
ref=np.empty_like(mos)
for r0 in range(0,H,1024):
    LA,LO=np.meshgrid(ys[r0:r0+1024]/d2m,xs/d2m+360,indexing='ij'); ref[r0:r0+1024]=blend_at(LA,LO,order=3)
D=mos-ref; valid=np.isfinite(D); del mos
# (a) local-consistency outliers
k=8; Hc,Wc=H//k,W//k
with np.errstate(all='ignore'): Dm=np.nanmedian(D[:Hc*k,:Wc*k].reshape(Hc,k,Wc,k),axis=(1,3))
wg=np.isfinite(Dm).astype(np.float32)
sm=gaussian_filter(np.where(wg>0,Dm,0)*wg,4)/np.maximum(gaussian_filter(wg,4),1e-3)
Dmed=median_filter(np.where(wg>0,Dm,sm),size=9)
Dl=zoom(Dmed,k,order=1); Dl=np.pad(Dl,((0,H-Dl.shape[0]),(0,W-Dl.shape[1])),mode='edge')[:H,:W]
valid&=~(np.abs(D-Dl)>np.where(cnt<=2,70,160))
# (b) gross blunders: connected blobs that disagree wildly with the 200 m DEM
big=valid&(np.abs(D)>200); lab,n=label(big)
mx=np.zeros(n+1,np.float32); np.maximum.at(mx,lab.ravel(),np.abs(np.where(big,D,0)).ravel()); sz=np.bincount(lab.ravel(),minlength=n+1)
bad=np.where((mx>900)|((mx>700)&(sz<10000)))[0]; bad=bad[bad>0]
valid&=~binary_dilation(np.isin(lab,bad),iterations=12); del lab,big
# (c) ragged single-DEM fringes, small islands
valid&=~((cnt<=1)&~binary_erosion(valid,iterations=10))
lab,n=label(valid); sz=np.bincount(lab.ravel()); valid&=sz[lab]>2500; del lab
D=np.where(valid,D,0).astype(np.float32)
# (d) despike
med=median_filter(D,size=5); sp=valid&(np.abs(D-med)>40); D[sp]=med[sp]; del med
print("valid %.1f%%, blunder blobs %d, spikes %d"%(100*valid.mean(),len(bad),sp.sum()))
# (e) push-pull fill of the difference field (smooth, continuous across gap edges)
def pushpull(v,w):
    if min(v.shape)<=2 or w.min()>0: return np.where(w>0,v/np.maximum(w,1e-6),0)
    h2,w2=(v.shape[0]+1)//2,(v.shape[1]+1)//2
    pv=np.zeros((h2*2,w2*2),np.float32); pw=np.zeros_like(pv); pv[:v.shape[0],:v.shape[1]]=v; pw[:w.shape[0],:w.shape[1]]=w
    cv=pv.reshape(h2,2,w2,2).sum((1,3)); cw=pw.reshape(h2,2,w2,2).sum((1,3))
    coarse=pushpull(cv,cw)
    up=zoom(coarse,2,order=1)[:v.shape[0],:v.shape[1]]
    a=np.clip(w,0,1)
    return a*np.where(w>0,v/np.maximum(w,1e-6),0)+(1-a)*up
wv=valid.astype(np.float32); Df=pushpull(D*wv,wv)
hole=~valid
for _ in range(3):
    g=gaussian_filter(Df,4); Df=np.where(hole,g,Df)
dist=distance_transform_edt(valid); t=np.clip(dist/12,0,1).astype(np.float32)
g=gaussian_filter(Df,3)
Dfin=np.where(valid,t*D+(1-t)*g,Df)
ctx=(ref+Dfin).astype(np.float32); np.save(S+"/work/ctx_valid.npy",valid)
def ctx_at(lat,lon):
    px=((lon-360)*d2m-X0)/P-0.5; py=(Y1-lat*d2m)/P-0.5
    return map_coordinates(ctx,[py,px],order=1,mode='nearest'),(px>4)&(px<W-5)&(py>4)&(py<H-5),map_coordinates(valid.astype(np.float32),[py,px],order=1,mode='nearest')
N,cell=4096,40.0
x=(np.arange(N)-(N-1)/2)*cell; h=np.zeros((N,N),np.float32); cov=np.zeros((N,N),np.float32)
for r0 in range(0,N,512):
    acc=0; cv=0
    for dx,dy in [(-.25,-.25),(.25,-.25),(-.25,.25),(.25,.25)]:
        XX,YY=np.meshgrid(x+dx*cell,x[r0:r0+512]+dy*cell); la,lo=inv_aeqd(XX,YY)
        v,i,c=ctx_at(la,lo); acc=acc+np.where(i,v,blend_at(la,lo)); cv=cv+np.where(i,c,0)
    h[r0:r0+512]=acc/4; cov[r0:r0+512]=cv/4
np.save(S+"/work/l2.npy",h); np.save(S+"/work/l2_cov.npy",cov)
hmin=float(np.floor(h.min()))-1; hstep=(float(h.max())+1-hmin)/65535.0
q=np.round((h-hmin)/hstep).astype(np.uint16); rgb=np.zeros((N,N,3),np.uint8); rgb[...,0]=q>>8; rgb[...,1]=q&255
Image.fromarray(rgb).save(OUT+"/l2.png",optimize=True)
meta['levels'][2].update(hmin=hmin,hstep=hstep,hmax=float(h.max())); meta['ctxCoverage']=float(cov.mean())
json.dump(meta,open(OUT+"/meta.json","w"),indent=1)
for fn in ("l2.png","meta.json"): shutil.copy(OUT+"/"+fn,DST+"/"+fn)
print("L2 range %.0f..%.0f, CTX stereo coverage of tile %.1f%%"%(h.min(),h.max(),100*cov.mean()))
