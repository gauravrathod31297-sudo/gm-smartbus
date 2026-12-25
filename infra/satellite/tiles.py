"""Turn the Sentinel-2 pictures (UTM zone 42 north, 10 m) into map tiles: tiles/{z}/{x}/{y}.webp, zoom 6 to 14."""
import json,math,sys,shutil
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
from PIL import Image
Image.MAX_IMAGE_PIXELS=None
here=Path(__file__).resolve().parent; out=here/'tiles'; tmp=here/'tmp'; Z=14; LOW=6; W=10980
a,e2,k0=6378137.0,0.00669437999014,0.9996
def utm(lat,lon):
    f=np.radians(lat); A=np.radians(lon-69)*np.cos(f); s=np.sin(f); N=a/np.sqrt(1-e2*s*s); T=np.tan(f)**2; ep=e2/(1-e2); C=ep*np.cos(f)**2
    M=a*((1-e2/4-3*e2**2/64-5*e2**3/256)*f-(3*e2/8+3*e2**2/32+45*e2**3/1024)*np.sin(2*f)+(15*e2**2/256+45*e2**3/1024)*np.sin(4*f)-35*e2**3/3072*np.sin(6*f))
    return 500000+k0*N*(A+(1-T+C)*A**3/6+(5-18*T+T*T+72*C-58*ep)*A**5/120),k0*(M+N*np.tan(f)*(A*A/2+(5-T+9*C+4*C*C)*A**4/24+(61-58*T+T*T+600*C-330*ep)*A**6/720))
def lonlat(x,y,z): n=2**z; return x/n*360-180,np.degrees(np.arctan(np.sinh(math.pi*(1-2*y/n))))
def save(p,rgba):
    p.parent.mkdir(parents=True,exist_ok=True); im=Image.fromarray(rgba)
    (im.convert('RGB') if (rgba[...,3]==255).all() else im).save(p,'WEBP',quality=78,method=4)
def base(job):
    x,y,src=job; c=(np.arange(256)+.5)/256; lon,lat=lonlat(x+c[None,:].repeat(256,0),y+c[:,None].repeat(256,1),Z); E,N=utm(lat,lon); res=np.zeros((256,256,4),np.uint8)
    for path,(ox,oy) in src:
        m=np.load(path,mmap_mode='r'); px,py=(E-ox)/10-.5,(oy-N)/10-.5; i,j=np.floor(px).astype(int),np.floor(py).astype(int)
        ok=(i>=0)&(j>=0)&(i<W-1)&(j<W-1)&(res[...,3]==0)
        if not ok.any(): continue
        i,j=np.clip(i,0,W-2),np.clip(j,0,W-2); j0,j1,i0,i1=j[ok].min(),j[ok].max()+2,i[ok].min(),i[ok].max()+2
        w=np.asarray(m[j0:j1,i0:i1]).astype(np.float32); jj,ii=np.clip(j-j0,0,w.shape[0]-2),np.clip(i-i0,0,w.shape[1]-2); fx,fy=(px-i)[...,None],(py-j)[...,None]
        four=[w[jj,ii],w[jj,ii+1],w[jj+1,ii],w[jj+1,ii+1]]; ok&=np.all([q.any(-1) for q in four],axis=0)
        v=(four[0]*(1-fx)+four[1]*fx)*(1-fy)+(four[2]*(1-fx)+four[3]*fx)*fy; res[ok,:3]=np.clip(v[ok]+.5,0,255).astype(np.uint8); res[ok,3]=255
    if res[...,3].any(): save(out/f'{Z}/{x}/{y}.webp',res); return x,y
def parent(job):
    z,x,y=job; big=np.zeros((512,512,4),np.float32)
    for dx in(0,1):
        for dy in(0,1):
            p=out/f'{z+1}/{2*x+dx}/{2*y+dy}.webp'
            if p.exists(): big[dy*256:dy*256+256,dx*256:dx*256+256]=np.asarray(Image.open(p).convert('RGBA'))
    al=big[...,3:]; s=lambda q:q.reshape(256,2,256,2,-1).sum((1,3)); n=s(al); rgb=s(big[...,:3]*al)/np.maximum(n,1); save(out/f'{z}/{x}/{y}.webp',np.concatenate([rgb+.5,np.where(n>=510,255,0)],-1).clip(0,255).astype(np.uint8))
if __name__=='__main__':
    shutil.rmtree(out,ignore_errors=True); tmp.mkdir(exist_ok=True); src=[]
    for t in sorted((here/'source').glob('*.tif')):
        with Image.open(t) as im:
            assert im.size==(W,W); o=im.tag_v2[33922]; np.save(tmp/(t.stem+'.npy'),np.asarray(im)); src.append((str(tmp/(t.stem+'.npy')),(o[3],o[4])))
    tx=lambda lon:(lon+180)/360*2**Z; ty=lambda lat:(1-math.asinh(math.tan(math.radians(lat)))/math.pi)/2*2**Z
    WEST,SOUTH,EAST,NORTH=69.95,22.50,71.08,24.42
    jobs=[(x,y,src) for x in range(int(tx(WEST)),int(tx(EAST))+1) for y in range(int(ty(NORTH)),int(ty(SOUTH))+1)]
    with ProcessPoolExecutor(12) as p:
        level={r for r in p.map(base,jobs,chunksize=16) if r}
        for z in range(Z-1,LOW-1,-1): level={(x//2,y//2) for x,y in level}; list(p.map(parent,[(z,x,y) for x,y in level],chunksize=8))
    shutil.rmtree(tmp); f=list(out.rglob('*.webp')); print(len(f),'tiles',round(sum(q.stat().st_size for q in f)/1e6),'MB')
    from collections import Counter; print(sorted(Counter(q.parts[-3] for q in f).items(),key=lambda q:int(q[0])))
