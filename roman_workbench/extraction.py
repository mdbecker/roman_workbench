"""Morphology cutouts, explicit relative weights and visit-level deduplication."""
import logging, math
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from itertools import islice
from pathlib import Path
from threading import local
import numpy as np
from scipy.ndimage import map_coordinates
from tqdm import tqdm
from .core import clean, sky_grid, stats, write_json, slug, now
from .config import BANDS,REGIONS
LOG=logging.getLogger(__name__)

def project(tree,grid):
    node=tree['roman']; meta=node['meta']; wcs=meta['wcs']; data=node['data']; ny,nx=data.shape
    try: x,y=wcs.invert(*grid,with_bounding_box=False)
    except TypeError: x,y=wcs.invert(*grid)
    x,y=np.asarray(x),np.asarray(y); inside=np.isfinite(x)&np.isfinite(y)&(x>=0)&(x<=nx-1)&(y>=0)&(y<=ny-1)
    if not inside.any(): return None
    x0=max(0,int(np.floor(x[inside].min()))); x1=min(nx,int(np.ceil(x[inside].max()))+1); y0=max(0,int(np.floor(y[inside].min()))); y1=min(ny,int(np.ceil(y[inside].max()))+1)
    sl=np.s_[y0:y1,x0:x1]; a=np.asarray(data[sl],dtype='f4'); good=np.isfinite(a)
    real_weight='weight' in node
    w=np.asarray(node['weight'][sl],dtype='f4') if real_weight else np.ones_like(a)
    good &= np.isfinite(w)&(w>0)
    if 'context' in node and node['context'].shape[-2:]==(ny,nx):
        c=np.asarray(node['context'][...,y0:y1,x0:x1]); ok=c!=0
        if ok.ndim>2: ok=np.any(ok,axis=tuple(range(ok.ndim-2)))
        good &=ok
    coords=[np.where(inside,y-y0,0),np.where(inside,x-x0,0)]
    def interp(v): return map_coordinates(v,coords,order=1,mode='constant',cval=0,prefilter=False)
    valid=inside&(interp(good.astype('f4'))>.9999)
    val=interp(np.where(good,a,0)); weight=interp(np.where(good,w,0)); valid &= np.isfinite(val)&np.isfinite(weight)&(weight>0); val[~valid]=np.nan; weight[~valid]=0
    err=np.full_like(val,np.nan)
    if 'err' in node and node['err'].shape==(ny,nx):
        e=np.asarray(node['err'][sl],dtype='f4'); eg=good&np.isfinite(e)&(e>=0)
        # Interpolated sigma, not exact covariance propagation. Conservative for positive errors.
        err=interp(np.where(eg,e,0)); err[~valid|(interp(eg.astype('f4'))<.9999)]=np.nan
    unit=getattr(data,'unit',None)
    if unit is None: unit=meta.get('bunit_data')
    if unit is None and hasattr(meta.get('basic',{}),'get'): unit=meta.get('basic',{}).get('bunit_data')
    if unit is None and hasattr(meta.get('photometry',{}),'get'): unit=meta.get('photometry',{}).get('bunit_data')
    # The Roman L3 flux step scales mosaic science and error arrays to MJy/sr.
    # Some prompt visit coadds store the calibrated arrays without a unit attribute.
    unit_inferred = (
        unit is None
        and meta.get('model_type') == 'MosaicModel'
        and meta.get('product_type') == 'p_visit_coadd'
        and meta.get('cal_step', {}).get('flux') == 'COMPLETE'
    )
    if unit_inferred:
        unit = 'MJy/sr'
    metadata={k:clean(v) for k,v in meta.items() if k!='wcs'}
    return {'science':val,'weight':weight,'err':err,'valid':valid,'unit':str(unit) if unit is not None else None,'unit_inferred':unit_inferred,'real_weight':real_weight,'metadata':metadata,'native_bounds':[x0,y0,x1,y1]}

class Accumulator:
    def __init__(self,shape,mode):
        self.mode=mode; self.shape=shape; self.total=np.zeros(shape,'f8'); self.weight=np.zeros(shape,'f8'); self.var=np.zeros(shape,'f8'); self.count=np.zeros(shape,'u2'); self.err_count=np.zeros(shape,'u2'); self.unit=None; self.unit_set=False; self.used=[]; self.skipped=[]; self.best=None; self.bestscore=(-1,-1); self.current=None; self.cur_visit=None
    def accept(self,p,patch):
        if patch is None or not patch['valid'].any(): return
        unit=patch['unit']; score=(int(patch['valid'].sum()),float(np.median(patch['weight'][patch['valid']])))
        provenance=dict(p,source_metadata=patch['metadata'],native_bounds=patch['native_bounds'],unit=unit,relative_weight_provided=patch['real_weight'])
        if patch.get('unit_inferred'):
            provenance['unit_source'] = 'Roman prompt visit coadd with completed L3 flux calibration'
        if self.mode=='single':
            if score>self.bestscore: self.best=(patch,provenance); self.bestscore=score
            return
        if not patch['real_weight'] or unit is None:
            self.skipped.append({'name':p['name'],'reason':'weighted mode requires source weight and known unit; use single mode to inspect'}); return
        if self.unit_set and unit!=self.unit:
            self.skipped.append({'name':p['name'],'reason':'incompatible science unit'}); return
        self.unit=unit; self.unit_set=True
        if self.cur_visit!=p['visit']:
            self.flush(); self.cur_visit=p['visit']; self.current={k:patch[k].copy() for k in ('science','weight','err','valid')}
        else:
            # Adjacent skycells of one visit may share exposures. Pick higher-weight pixel, do not add it twice.
            c=self.current; use=patch['valid']&((~c['valid'])|(patch['weight']>c['weight']))
            for k in c: c[k][use]=patch[k][use]
            if not use.any(): return
        self.used.append(provenance)
    def flush(self):
        if self.current is None:return
        c=self.current; v=c['valid']; w=np.where(v,c['weight'],0).astype('f8'); self.total+=np.where(v,c['science'],0)*w; self.weight+=w; self.count+=v; ev=v&np.isfinite(c['err']); self.var+=np.where(ev,c['err'],0).astype('f8')**2*w**2; self.err_count+=ev; self.current=None
    def finish(self):
        if self.mode=='single':
            if self.best is None:return None
            p,prov=self.best; return dict(science=p['science'],weight=p['weight'],uncertainty=p['err'],coverage=p['valid'].astype('u2'),valid=p['valid'],unit=p['unit'],used=[prov],skipped=self.skipped,weight_type='source relative weight' if p['real_weight'] else 'binary support only')
        self.flush(); v=self.weight>0
        if not v.any():return None
        a=np.full(self.shape,np.nan,'f4'); e=a.copy(); a[v]=(self.total[v]/self.weight[v]).astype('f4'); good=v&(self.count==self.err_count); e[good]=(np.sqrt(self.var[good])/self.weight[good]).astype('f4')
        return dict(science=a,weight=self.weight.astype('f4'),uncertainty=e,coverage=self.count,valid=v,unit=self.unit,used=self.used,skipped=self.skipped,weight_type='sum of archive relative weights across distinct prompt visits; not guaranteed inverse variance')

def save_band(root,sid,band,r):
    layers={}; folder=root/'samples'/sid; folder.mkdir(parents=True,exist_ok=True)
    for key,dt in [('science','<f4'),('weight','<f4'),('uncertainty','<f4'),('coverage','<u2'),('valid','u1')]:
        path=folder/(band+'_'+key+'.bin'); r[key].astype(dt).tofile(path); layers[key]={'file':str(path.relative_to(root)),'dtype':dt}
    return dict(filter=band,wavelength_um=BANDS[band],layers=layers,unit=r['unit'],statistics=stats(r['science']),valid_fraction=float(r['valid'].mean()),center_valid=bool(r['valid'][r['valid'].shape[0]//2,r['valid'].shape[1]//2]),products=r['used'],skipped_products=r['skipped'],weight_type=r['weight_type'],uncertainty_note='Approximate interpolated sigma; weighted combination assumes distinct visits independent; ignores resampling covariance and systematics.',coverage_note='Number of distinct contributing prompt visits, not exposure count')

def project_products(archive, products, targets, grids, workers, lookahead=None):
    # A deeper pending queue lets fast readers keep working behind a slow
    # product while retaining deterministic visit order for accumulation.
    lookahead = 2 * workers if lookahead is None else lookahead
    if workers < 1 or lookahead < workers:
        raise ValueError('lookahead must be at least the positive worker count')
    clients = local()

    def read(product):
        patches, failures = [], []
        name = product['name']
        selected = targets[product['uri']]
        LOG.info('Read %s for %d samples', name, len(selected))
        try:
            if workers > 1 and not hasattr(clients, 'archive'):
                clients.archive = type(archive)()
            reader = clients.archive if workers > 1 else archive
            with reader.open(product['uri']) as tree:
                for target in selected:
                    try:
                        patches.append((target, project(tree, grids[target])))
                    except Exception as exc:
                        error = type(exc).__name__
                        failures.append({'id': target, 'product': name, 'error': error})
                        LOG.warning('Patch failed %s: %s', target, error)
        except Exception as exc:
            error = type(exc).__name__
            failures.append({'product': name, 'error': error})
            LOG.warning('Product failed %s: %s', name, error)
        return product, patches, failures

    if workers == 1:
        yield from map(read, products)
        return

    remaining = iter(products)
    with ThreadPoolExecutor(max_workers=workers) as executor:
        # Bound the number of outstanding cutouts and consume them in visit order.
        pending = deque(executor.submit(read, p) for p in islice(remaining, lookahead))
        while pending:
            yield pending.popleft().result()
            product = next(remaining, None)
            if product is not None:
                pending.append(executor.submit(read, product))


def extract_batch(root,archive,objects,products,args):
    n=args.size; scale=args.scale; grids={o['id']:sky_grid(o['ra'],o['dec'],n,scale) for o in objects}; samples={o['id']:dict(o,sample_id=slug(o['id']+f'|{n}|{scale}|{args.mode}|{args.requested}|{args.required}'),width=n,height=n,scale_arcsec=scale,wcs={'projection':'TAN','frame':'ICRS','row0':'north','col0':'east','crval':[o['ra'],o['dec']],'crpix_zero_based':[(n-1)/2,(n-1)/2],'fits_header':{'CTYPE1':'RA---TAN','CTYPE2':'DEC--TAN','CRVAL1':o['ra'],'CRVAL2':o['dec'],'CRPIX1':(n+1)/2,'CRPIX2':(n+1)/2,'CDELT1':-scale/3600,'CDELT2':-scale/3600,'CUNIT1':'deg','CUNIT2':'deg','RADESYS':'ICRS'}},bands=[],quality=o.get('quality',REGIONS.get(o['region'],{}).get('quality','Synthetic only')),split=o.get('split',REGIONS.get(o['region'],{}).get('split','demo')),extraction_mode=args.mode) for o in objects}; attempts=[]
    targets = {}
    for obj in objects:
        for uri in dict.fromkeys(obj['candidate_products']):
            targets.setdefault(uri, []).append(obj['id'])
    workers = getattr(args, 'workers', 1)
    lookahead = getattr(args, 'lookahead', None)
    for band in args.requested:
        acc={o['id']:Accumulator((n,n),args.mode) for o in objects}
        band_products = sorted(
            (p for p in products if p['band'] == band and p['uri'] in targets),
            key=lambda p: (p['visit'], p['skycell'], p['uri']),
        )
        projected = project_products(archive, band_products, targets, grids, workers, lookahead)
        for p, patches, failures in tqdm(projected, total=len(band_products), desc=f'Extract {band}', unit='product', disable=None, delay=0.5):
            attempts.extend(failures)
            for target, patch in patches:
                try:
                    acc[target].accept(p, patch)
                except Exception as exc:
                    error = type(exc).__name__
                    attempts.append({'id': target, 'product': p['name'], 'error': error})
                    LOG.warning('Patch failed %s: %s', target, error)
        for o in objects:
            r=acc[o['id']].finish(); s=samples[o['id']]
            if r is None:
                attempts.append({'id':o['id'],'band':band,'status':'no usable image','skipped':acc[o['id']].skipped}); continue
            frac=r['valid'].mean(); mid=r['valid'][n//2,n//2]
            if frac<args.min_valid or not mid:
                attempts.append({'id':o['id'],'band':band,'status':'insufficient coverage','fraction':float(frac),'center_valid':bool(mid)}); continue
            s['bands'].append(save_band(root,s['sample_id'],band,r))
    accepted=[]
    for s in samples.values():
        s['missing_bands']=[b for b in args.requested if b not in {x['filter'] for x in s['bands']}]; s.pop('candidate_products',None)
        if set(args.required)&set(s['missing_bands']):
            attempts.append({'id':s['id'],'status':'required bands missing','missing':s['missing_bands']})
            import shutil
            shutil.rmtree(root/'samples'/s['sample_id'],ignore_errors=True)
            continue
        if not s['bands']: continue
        write_json(root/'samples'/s['sample_id']/'metadata.json',s); accepted.append(s)
    return accepted,attempts
