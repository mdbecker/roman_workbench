import json, math, hashlib, re, datetime, os
from pathlib import Path
from collections.abc import Mapping
import numpy as np

def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def clean(v, depth=0):
    if v is np.ma.masked or v is None: return None
    if depth>8: return str(type(v).__name__)
    if isinstance(v,(str,bool,int)): return v.split('?')[0] if isinstance(v,str) and re.search(r'[?&](?:X-Amz-|signature=|token=|credential=)',v,re.I) else v
    if isinstance(v,(float,np.floating)): return float(v) if np.isfinite(v) else None
    if isinstance(v,np.integer): return int(v)
    if isinstance(v,Mapping) or hasattr(v,'items'): return {str(k):clean(x,depth+1) for k,x in v.items() if not re.search(r'token|password|credential|signature|secret',str(k),re.I)}
    if isinstance(v,(list,tuple)): return [clean(x,depth+1) for x in v]
    if isinstance(v,np.ndarray): return clean(v.tolist(),depth+1) if v.size<=512 else {'shape':list(v.shape),'dtype':str(v.dtype)}
    return str(v)[:2000]
def write_json(path,obj):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True); tmp=path.with_suffix(path.suffix+'.tmp'); tmp.write_text(json.dumps(clean(obj),indent=2,allow_nan=False)); os.replace(tmp,path)
def read_json(path): return json.loads(Path(path).read_text())
def slug(s): return re.sub('[^A-Za-z0-9_.-]+','_',s).strip('.')[:100]+'_'+hashlib.sha256(s.encode()).hexdigest()[:10]
def stats(a):
    v=a[np.isfinite(a)]; v=v[::max(1,len(v)//250000)]
    if not len(v): return {}
    return {'min':float(v.min()),'max':float(v.max()),'median':float(np.median(v)),'mean':float(v.mean(dtype=np.float64)),'std':float(v.std(dtype=np.float64)),'percentiles':dict(zip(['0.5','1','5','50','95','98.5','99','99.5','99.9'],np.percentile(v,[.5,1,5,50,95,98.5,99,99.5,99.9]).tolist()))}
def sex(s,hours=False):
    s=str(s).strip().strip('()').replace('−','-'); vals=re.split(r'[:\s]+',s)
    if len(vals)==1: return float(vals[0])*(15 if hours else 1)
    sign=-1 if vals[0].startswith('-') else 1
    return sign*(abs(float(vals[0]))+float(vals[1])/60+float(vals[2])/3600)*(15 if hours else 1)
def sky_grid(ra,dec,n,scale):
    yy,xx=np.indices((n,n),dtype=np.float64); c=(n-1)/2
    return pixel_to_sky(xx,yy,ra,dec,n,scale)
def pixel_to_sky(x,y,ra,dec,n,scale):
    c=(n-1)/2; xi=np.deg2rad(-(x-c)*scale/3600); eta=np.deg2rad(-(y-c)*scale/3600)
    r,d=np.deg2rad([ra,dec]); den=np.cos(d)-eta*np.sin(d)
    return np.rad2deg(r+np.arctan2(xi,den))%360,np.rad2deg(np.arctan2(np.sin(d)+eta*np.cos(d),np.hypot(den,xi)))
def sky_to_pixel(ra,dec,ra0,dec0,n,scale):
    r,d,r0,d0=(np.deg2rad(v) for v in (ra,dec,ra0,dec0)); dr=r-r0; den=np.sin(d0)*np.sin(d)+np.cos(d0)*np.cos(d)*np.cos(dr)
    if np.any(den<=0): raise ValueError('Outside TAN hemisphere')
    x=np.cos(d)*np.sin(dr)/den; y=(np.cos(d0)*np.sin(d)-np.sin(d0)*np.cos(d)*np.cos(dr))/den
    return (n-1)/2-np.rad2deg(x)*3600/scale,(n-1)/2-np.rad2deg(y)*3600/scale
def angular_sep(a,b,c,d):
    r1,d1,r2,d2=np.deg2rad([a,b,c,d]); q=np.sin((d2-d1)/2)**2+np.cos(d1)*np.cos(d2)*np.sin((r2-r1)/2)**2
    return float(np.rad2deg(2*np.arcsin(np.sqrt(np.clip(q,0,1)))))
