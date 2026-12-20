import gzip
import argparse,csv,json,logging,sys,hashlib,platform
from pathlib import Path
from contextlib import contextmanager
from types import SimpleNamespace
import numpy as np
from tqdm import tqdm
from tqdm.contrib.logging import logging_redirect_tqdm
from . import __version__
from .config import REGIONS,BANDS,CATALOGS,load_dataset_spec
from .core import write_json,read_json,now,sky_to_pixel,sky_grid,pixel_to_sky,slug
from .catalogs import get_catalog,from_csv,hops99,carina,obj
from .archive import Archive,visit_list,scan_objects,products_from_csv
from .extraction import extract_batch
from .batching import group_by_products
from .taxonomy import TAXONOMY, CLASS_BY_ID
LOG=logging.getLogger('roman-explorer')

def args_common(p):
    source = p.add_mutually_exclusive_group()
    source.add_argument('--region',choices=list(REGIONS),default='orion')
    source.add_argument('--dataset-spec',type=Path,help='Versioned Roman release JSON for building a scan plan')
    p.add_argument('--catalog',choices=[*CATALOGS,'carina'],action='append'); p.add_argument('--objects',type=Path,help='CSV id,ra_deg,dec_deg[,label,group_id,extent_arcsec]'); p.add_argument('--visits',type=Path); p.add_argument('--product-list',type=Path,help='Optional MAST product CSV with uri and optional s_region; still restrict official visits'); p.add_argument('--cache',type=Path,default=Path('.roman-cache')); p.add_argument('--refresh',action='store_true'); p.add_argument('--catalog-mirrors',type=Path,help='Override ranked catalog mirror JSON'); p.add_argument('--size',type=int,help='Cutout width in pixels (dataset default or 1024)'); p.add_argument('--scale',type=float,help='Pixel scale in arcsec (dataset default or 0.11)'); p.add_argument('--bands',nargs='+',choices=BANDS,default=None); p.add_argument('--required',nargs='+',choices=BANDS,help='Required filters (dataset default or F213 for regions)'); p.add_argument('--out',type=Path,required=True); p.add_argument('--limit',type=int,default=0,help='Limit number of historical objects scanned, useful for plane'); p.add_argument('--seed',type=int,default=42)

def settings(a):
    spec_path = getattr(a, 'dataset_spec', None)
    a.release = load_dataset_spec(spec_path) if spec_path else None
    if a.release is not None:
        if a.catalog:
            raise ValueError('Use objects_csv or --objects with --dataset-spec')
        a.region = a.release['region']
        if a.objects is None and 'objects_csv' in a.release:
            a.objects = spec_path.parent / a.release['objects_csv']
        if a.objects is None:
            raise ValueError('Dataset spec requires objects_csv or --objects')
    defaults = a.release if a.release is not None else REGIONS[a.region]
    a.requested = list(dict.fromkeys(a.bands or defaults['bands']))
    default_required = defaults.get('required', a.requested if a.release is not None else ['F213'])
    a.required = list(dict.fromkeys(a.required or default_required))
    if a.size is None:
        a.size = defaults.get('size', 1024)
    if a.scale is None:
        a.scale = defaults.get('scale', .11)
    if not set(a.required)<=set(a.requested): raise ValueError('All required filters must be requested')
    if not (32<=a.size<=4096 and 0<a.scale<=1 and a.limit>=0):raise ValueError('size 32..4096; scale >0 and <=1; limit >=0')
    return a

def scan(a,benchmark=False):
    a.cache.mkdir(parents=True,exist_ok=True); a.out.mkdir(parents=True,exist_ok=True)
    if a.objects: objects=from_csv(a.objects,a.region)
    elif benchmark: objects=[hops99()] if a.region=='orion' else carina() if a.region=='carina' else (_ for _ in ()).throw(ValueError('Benchmarks supported for Orion and Carina'))
    else:
        catalogs = a.catalog or REGIONS[a.region].get('catalogs', [])
        if not catalogs:
            raise ValueError(f'No default targets for region {a.region}. Supply --objects CSV.')
        objects=[]
        for name in catalogs: objects+=get_catalog(name,a.region,a.cache,a.refresh,getattr(a,'catalog_mirrors',None))
    objects=list({o['id']:o for o in objects}.values()); objects=[objects[i] for i in np.random.default_rng(a.seed).permutation(len(objects))]
    if a.limit: objects=objects[:a.limit]
    if a.region=='plane' and not a.limit and not a.objects: raise ValueError('Use --limit for initial plane metadata searches; full survey is large.')
    release = getattr(a, 'release', None)
    archive_options = {'dataset_spec': release} if release is not None else {}
    visits = visit_list(a.region, a.cache, a.visits, a.refresh, **archive_options)
    if a.product_list:
        products = products_from_csv(a.product_list, a.region, visits, **archive_options)
    else:
        products = Archive().products(a.region, objects, visits, a.cache, a.refresh, **archive_options)
    matches=scan_objects(objects,products,a.size,a.scale,a.required,a.requested)
    plan=dict(schema_version=2,region=a.region,created_utc=now(),size=a.size,scale=a.scale,requested=a.requested,required=a.required,seed=a.seed,products=products,objects=matches,visit_count=len(visits),notes='Metadata candidate matches only. No science pixels read. Conservative bounding footprints/visit centers; WCS and valid coverage checked during extraction.')
    if release is not None:
        plan['dataset_spec'] = release
        for obj in matches:
            obj.update(quality=release.get('quality', 'Roman archive'), split=release.get('split', 'unassigned'))
    write_json(a.out/'scan.json',plan)
    with (a.out/'coverage.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=['id','ra','dec','group_id','historical_class','candidate_bands','status','candidate_product_count']); w.writeheader()
        for o in matches:w.writerow({**{k:o[k] for k in ['id','ra','dec','group_id','historical_class','status']},'candidate_bands':';'.join(o['candidate_bands']),'candidate_product_count':len(o['candidate_products'])})
    LOG.info('Scan: %d objects; %d metadata candidates; %d products. %s',len(matches),sum(o['status']=='candidate' for o in matches),len(products),a.out/'coverage.csv'); return plan

def manifest(root,plan,mode,kind,existing=None):
    identity=hashlib.sha256(json.dumps({k:plan[k] for k in ('region','size','scale','requested','required','seed')},sort_keys=True).encode()).hexdigest()[:16]
    # Dataset namespace includes output path to separate experiments; preserve on resume.
    return existing or dict(schema_version=2,dataset_id=identity+'-'+slug(str(root.resolve()))[-10:],dataset_kind=kind,created_utc=now(),software_version=__version__,region=plan['region'],parameters={k:plan[k] for k in ('size','scale','requested','required','seed')},mode=mode,samples=[],attempts=[],notes=['Candidate labels require visual review. No catalog nonmatch is automatically a negative.','Float32 calibrated morphology arrays, not precision photometry. North-up east-left TAN grid. No PSF matching or sky matching by default.','Coverage is number of prompt visits. Source weights are relative, not guaranteed inverse variance.'])
def extract(a,plan,archive,kind='roman'):
    root=a.out; root.mkdir(parents=True,exist_ok=True); path=root/'dataset.json'; old=read_json(path) if path.exists() else None
    if old and not a.resume: raise ValueError('Dataset already exists: use --resume or choose another --out')
    if old and (old['parameters']!={k:plan[k] for k in ('size','scale','requested','required','seed')} or old['mode']!=a.mode or old['dataset_kind']!=kind or old['region']!=plan['region'] or old.get('dataset_spec')!=plan.get('dataset_spec')): raise ValueError('Resume settings differ. Use another output directory.')
    ds=manifest(root,plan,a.mode,kind,old); a.requested=plan['requested']; a.required=plan['required']; a.size=plan['size']; a.scale=plan['scale']; done={s['id'] for s in ds['samples']}; pending=[o for o in plan['objects'] if o['status']=='candidate' and o['id'] not in done]
    if 'dataset_spec' in plan:
        ds['dataset_spec'] = plan['dataset_spec']
    write_json(path,ds)
    cursor=0
    # Reorder only a cohort that fits the remaining acceptance budget. Reserve
    # candidates are still considered in original plan order after rejections.
    group_products=getattr(a,'group_products',False)
    original_order={o['id']:i for i,o in enumerate(pending)}
    existing_count=len(ds['samples'])
    while cursor<len(pending) and len(ds['samples'])<a.n:
        remaining=a.n-len(ds['samples'])
        count=remaining if group_products else min(a.batch,remaining)
        cohort=pending[cursor:cursor+count]; cursor+=len(cohort)
        if group_products:
            cohort=group_by_products(cohort,a.batch)
        for start in range(0,len(cohort),a.batch):
            group=cohort[start:start+a.batch]
            samples,attempts=extract_batch(root,archive,group,plan['products'],a)
            ds['samples']+=samples; ds['attempts']+=attempts
            if group_products:
                ds['samples'][existing_count:]=sorted(ds['samples'][existing_count:],key=lambda s:original_order[s['id']])
            ds['updated_utc']=now(); write_json(path,ds); LOG.info('%d/%d samples accepted',len(ds['samples']),a.n)
    if not ds['samples']: LOG.warning('No usable samples; inspect %s',path)
    return ds

class DemoArchive:
    """Synthetic data with known different visits, masks, overlapping cells and wavelengths."""
    @contextmanager
    def open(self,uri):
        p=uri.split('/'); band=p[-1]; cell=int(p[-2]); visit=int(p[-3]); n=224; ra=83.8;dec=-5.4;scale=.8; yy,xx=np.indices((n,n)); x=xx-112+cell*45; y=yy-112; rng=np.random.default_rng(71+visit); data=rng.normal(.02,.006,(n,n)).astype('f4'); strength=.8 if band=='F213' else .12
        for sx,sy in [(-30,-12),(0,0),(28,18)]:
            u=(x-sx)*.82+(y-sy)*.57; v=-(x-sx)*.57+(y-sy)*.82
            for k in [-23,-13,12,23]: data+=strength*np.exp(-((u-k)/4)**2-(v/1.7)**2)
            data+=.7*np.exp(-((x-sx)**2+(y-sy)**2)/3)
        for sx,sy in rng.uniform(-105,105,(50,2)): data+=.15*np.exp(-((x-sx)**2+(y-sy)**2)/2)
        class W:
            def invert(self,r,d,**kw):
                X,Y=sky_to_pixel(r,d,ra,dec,n,scale); return X+.5-cell*45,Y+.5
        weight=np.ones_like(data)*(visit+1); weight[:8,:]=0; weight[:,-8:]=0
        yield {'roman':{'meta':{'wcs':W(),'bunit_data':'MJy/sr','synthetic':True,'visit':visit},'data':data,'weight':weight,'err':np.ones_like(data)*.006}}

def demo(a):
    a.out.mkdir(parents=True,exist_ok=True); a.mode='weighted'; a.n=3;a.batch=3;a.min_valid=.9;a.resume=False; a.size=128;a.scale=.8;a.requested=['F062','F106','F129','F146','F158','F184','F213'];a.required=['F213']; a.seed=42
    objects=[]
    for i,(x,y) in enumerate([(82,100),(112,112),(140,130)]):
        r,d=pixel_to_sky(x,y,83.8,-5.4,224,.8); objects.append(obj(f'SYNTHETIC-{i+1}',float(r),float(d),'demo','synthetic_outflow','generated; not Roman',{'purpose':'UI testing only'}))
    products=[dict(uri=f'synthetic/{v}/{c}/{b}',name=f'synthetic_{v}_{c}_{b}',band=b,visit=f'visit{v}',skycell=f'cell{c}',program=0) for v in range(2) for c in range(2) for b in a.requested]
    plan=dict(region='demo',size=a.size,scale=a.scale,requested=a.requested,required=a.required,seed=a.seed,products=products,objects=scan_objects(objects,products,a.size,a.scale,a.required,a.requested)); return extract(a,plan,DemoArchive(),'synthetic')

def validate(root):
    root=Path(root); ds=read_json(root/'dataset.json'); problems=[]
    if ds.get('schema_version')!=2:problems.append('Wrong schema')
    seen=set()
    for s in tqdm(ds['samples'], desc='Validate dataset', unit='sample', disable=None, delay=0.5):
        sid=s['sample_id']; n=s['width']*s['height']; bands={b['filter'] for b in s['bands']}
        if sid in seen:problems.append(f'{sid} duplicate')
        seen.add(sid)
        if not set(ds['parameters']['required'])<=bands:problems.append(f'{sid} required band missing')
        for b in s['bands']:
            for k,v in b['layers'].items():
                p=(root/v['file']).resolve(); expected=n*np.dtype(v['dtype']).itemsize
                if not p.is_relative_to(root.resolve()) or not p.is_file() or p.stat().st_size!=expected:problems.append(f'{sid} {b["filter"]} {k}: missing/wrong size')
            try:
                x=np.fromfile(root/b['layers']['science']['file'],dtype='<f4'); mask=np.fromfile(root/b['layers']['valid']['file'],dtype='u1').astype(bool)
                if not np.array_equal(np.isfinite(x),mask):problems.append(f'{sid} validity mismatch')
            except (OSError,ValueError):pass
    write_json(root/'quality_report.json',{'checked':len(ds['samples']),'errors':problems,'utc':now()}); print(f'{len(ds["samples"])} samples; {len(problems)} errors'); return not problems and bool(ds['samples'])

def ignored_region_mask(shapes, height, width):
    """Rasterize ignored area geometry; point and line annotations have no area."""
    mask = np.zeros((height, width), dtype=bool)
    for sh in shapes:
        if sh.get('kind') not in ('box', 'polygon'):
            continue
        pts = np.asarray(sh.get('points', []), dtype=float)
        if (pts.ndim != 2 or pts.shape[1] != 2 or not np.isfinite(pts).all()
                or len(pts) < (3 if sh['kind'] == 'polygon' else 2)):
            continue
        lo = np.maximum(np.floor(pts.min(0)).astype(int), 0)
        hi = np.minimum(np.ceil(pts.max(0)).astype(int) + 1, [width, height])
        x0, y0 = lo; x1, y1 = hi
        if x1 <= x0 or y1 <= y0:
            continue
        if sh['kind'] == 'box':
            mask[y0:y1, x0:x1] = True
        else:
            yy, xx = np.ogrid[y0:y1, x0:x1]
            inside = np.zeros((y1-y0, x1-x0), dtype=bool)
            for (ax, ay), (bx, by) in zip(pts, np.roll(pts, -1, axis=0)):
                if ay != by:
                    inside ^= ((ay > yy) != (by > yy)) & (xx < (bx-ax)*(yy-ay)/(by-ay)+ax)
            mask[y0:y1, x0:x1] |= inside
    return mask

def eligible_detection_shapes(ann, s, bands, classes=None):
    legacy_ok = ann.get('visibility') in ('visible','partial') and ann.get('classification') not in ('unknown',None,'')
    eligible_shapes = []
    for sh in ann.get('shapes', []):
        if sh.get('kind') not in ('box', 'polygon'): continue
        label = sh.get('label') or ann.get('classification')
        if label not in CLASS_BY_ID or label == 'unknown' or (classes is not None and label not in classes): continue
        if ann.get('coverage_policy') == 'class_specific_v1' and not CLASS_BY_ID[label]['exportable']: continue
        if not ((sh.get('eligibility','legacy') == 'legacy' and legacy_ok) or
                (sh.get('eligibility') == 'eligible' and sh.get('association') in ('supported','independent'))): continue
        # Missing metadata preserves legacy eligibility; an explicit empty list
        # confirms no filter. A multiband input needs at least one confirmed band.
        confirmed = sh.get('confirmed_bands')
        if sh.get('origin') in ('human','AI','ai','import') and not confirmed: continue
        if confirmed is not None and (not isinstance(confirmed, list)
                or not all(isinstance(b, str) for b in confirmed)
                or not set(bands).intersection(confirmed)): continue
        pts = np.asarray(sh.get('points', []), dtype=float)
        if (pts.ndim != 2 or pts.shape[1] != 2 or len(pts) < (3 if sh['kind']=='polygon' else 2)
                or not np.isfinite(pts).all() or np.any(pts < 0)
                or np.any(pts >= [s['width'],s['height']]) or np.any(np.ptp(pts,axis=0)<=0)): continue
        eligible_shapes.append(sh)
    return eligible_shapes

def review_coverage_masks(regions, classes, height, width):
    """Safe negative mask by intersection of per-class adjudicated areas.

    Later review records supersede earlier non-excluded records. Exclusions
    override adjudicated regions regardless of order.
    Rasterize accepted boxes inward to avoid granting boundary pixels outside
    the reviewed region. Excluded regions use the conservative legacy mask.
    """
    safe = np.ones((height, width), dtype=bool) if classes else np.zeros((height, width), dtype=bool)
    excluded = np.zeros_like(safe)
    for label in classes:
        confirmed = np.zeros_like(safe)
        for region in regions:
            if not isinstance(region, dict):
                raise ValueError('Invalid review region')
            labels, status = region.get('classes'), region.get('status')
            if not isinstance(labels, list) or any(x not in CLASS_BY_ID for x in labels):
                raise ValueError('Invalid review region classes')
            if status not in {'unsearched','partially_searched','fully_searched','adjudicated','excluded'}:
                raise ValueError('Invalid review region status')
            if not labels and status != 'excluded':
                raise ValueError('Review region requires classes')
            if label not in labels and not (status == 'excluded' and not labels):
                continue
            pts = np.asarray(region.get('points'), dtype=float)
            if (pts.ndim != 2 or pts.shape[1] != 2 or not np.isfinite(pts).all()
                    or region.get('kind') not in ('box','polygon')
                    or len(pts) < (3 if region['kind']=='polygon' else 2)
                    or np.any(pts < 0) or np.any(pts >= [width,height])
                    or np.any(np.ptp(pts,axis=0)<=0)):
                raise ValueError('Invalid review region geometry')
            area = ignored_region_mask([region], height, width)
            if status == 'adjudicated':
                if region['kind'] == 'box':
                    area[:] = False
                    lo = np.ceil(pts.min(0)).astype(int)
                    hi = np.floor(pts.max(0)).astype(int)+1
                    area[lo[1]:hi[1],lo[0]:hi[0]] = True
                confirmed |= area
            elif status == 'excluded':
                excluded |= area
            else:
                confirmed &= ~area
        safe &= confirmed
    safe &= ~excluded
    return safe, excluded

def export(a):
    root=a.dataset; ds=read_json(root/'dataset.json'); reviews=read_json(a.annotations); a.out.mkdir(parents=True,exist_ok=True)
    if reviews.get('dataset_id')!=ds['dataset_id']: raise ValueError('Annotation dataset ID mismatch')
    annotations=reviews.get('annotations',{}); rows=[]; coco={'images':[],'annotations':[],'categories':[]}; splits={}; system_splits={}
    if ds['dataset_kind']!='roman' and not a.allow_synthetic:raise ValueError('Synthetic data cannot be exported as science; --allow-synthetic for tests')
    training_classes = set(getattr(a,'classes',None) or [])
    if not training_classes:
        training_classes = {sh.get('label') or annotations[s['sample_id']].get('classification')
            for s in ds['samples'] if s['sample_id'] in annotations
            for sh in eligible_detection_shapes(annotations[s['sample_id']],s,a.bands)}
    if not training_classes <= CLASS_BY_ID.keys():
        raise ValueError('Unknown export class')
    for s in tqdm(ds['samples'], desc='Export dataset', unit='sample', disable=None, delay=0.5):
        ann=annotations.get(s['sample_id']);
        if not ann:continue
        eligible_shapes = eligible_detection_shapes(ann, s, a.bands, training_classes)
        scoped = ann.get('coverage_policy') == 'class_specific_v1' or 'review_regions' in ann
        safe, excluded = review_coverage_masks(ann.get('review_regions',[]), training_classes, s['height'], s['width']) if scoped else (None,None)
        if not eligible_shapes and not (scoped and safe.any()): continue
        # Negative classes require an explicit reviewed identification, not an invisible catalog object.
        split=s['split']; group=s['group_id']; old=splits.setdefault(group,split)
        if old!=split:raise ValueError(f'Group leakage: {group}')
        for sh in ann.get('shapes', []):
            system=sh.get('physical_system_id') or sh.get('system_id')
            if system and system_splits.setdefault(system,split)!=split:
                raise ValueError(f'Physical system leakage: {system}')
        available={b['filter']:b for b in s['bands']};
        if not set(a.bands)<=available.keys():continue
        ix=len(rows); arr=np.stack([np.fromfile(root/available[b]['layers']['science']['file'],dtype='<f4').reshape(s['height'],s['width']) for b in a.bands]); name=f'{s["sample_id"]}.npz'; ignored = [sh for sh in ann.get('shapes', []) if sh not in eligible_shapes]
        # Positive geometry takes precedence over overlapping ignore regions.
        ignore = ignored_region_mask(ignored, s['height'], s['width'])
        if scoped:
            ignore |= ~safe
        ignore &= ~ignored_region_mask(eligible_shapes, s['height'], s['width'])
        if scoped:
            ignore |= excluded | ~np.all(np.isfinite(arr),axis=0)
        np.savez_compressed(a.out/name,science=arr,valid=np.isfinite(arr),bands=np.array(a.bands),ignore=ignore)
        rows.append(dict(sample_id=s['sample_id'],file=name,group_id=group,split=split,annotation={**ann,'shapes':eligible_shapes},ignored_shapes=ignored,ra=s['ra'],dec=s['dec'],wcs=s.get('wcs'),bands=a.bands)); coco['images'].append(dict(id=ix+1,file_name=name,width=s['width'],height=s['height']))
        for sh in eligible_shapes:
            pts=np.asarray(sh.get('points',[]),dtype=float)
            if pts.ndim!=2 or pts.shape[1]!=2 or sh['kind'] not in ('box','polygon') or len(pts)<(3 if sh['kind']=='polygon' else 2) or not np.isfinite(pts).all():continue
            label=sh.get('label') or ann.get('classification','unknown')
            if label=='unknown' or sh.get('eligibility','legacy') not in ('eligible','legacy'):continue
            cid=CLASS_BY_ID[label]['numeric_id']; lo=pts.min(0); hi=pts.max(0); wh=hi-lo
            if np.any(wh<=0):continue
            if sh['kind']=='polygon' and len(pts)>=3: area=abs(np.dot(pts[:,0],np.roll(pts[:,1],1))-np.dot(pts[:,1],np.roll(pts[:,0],1)))/2; seg=[pts.ravel().tolist()]
            else: area=float(np.prod(wh));seg=[]
            coco['annotations'].append(dict(id=len(coco['annotations'])+1,image_id=ix+1,category_id=cid,bbox=[*lo.tolist(),*wh.tolist()],area=float(area),segmentation=seg,iscrowd=0,**{key:sh[key] for key in ('object_id','geometry_id','physical_system_id','candidate_id') if key in sh}))
    coco['categories']=[dict(id=CLASS_BY_ID[k]['numeric_id'],name=k) for k in sorted(training_classes,key=lambda k:CLASS_BY_ID[k]['numeric_id'])]; write_json(a.out/'training_manifest.json',{'source_dataset':ds['dataset_id'],'dataset_kind':ds['dataset_kind'],'rows':rows,'taxonomy_version':TAXONOMY['version'],'class_mapping':{k:CLASS_BY_ID[k]['numeric_id'] for k in sorted(training_classes)},'note':'NPZ scientific channels; ignore is a 2D boolean loss mask (true means ignore; positives take precedence). COCO image references NPZ not RGB files; COCO-only consumers must explicitly honor ignored_shapes or the NPZ mask. Development/holdout split by region; no random patch split.'}); write_json(a.out/'coco.json',coco); print(f'Exported {len(rows)} samples')

def main(argv=None):
    p=argparse.ArgumentParser(prog='roman-explorer'); p.add_argument('--version',action='version',version=__version__); sub=p.add_subparsers(dest='command',required=True)
    for cmd in ('scan','extract','benchmark','coverage'):
        q=sub.add_parser(cmd); args_common(q)
        if cmd in ('extract','benchmark'):
            q.add_argument('--workers', type=int, default=8,
                           help='Concurrent product readers (1–12, default: 8)')
            q.add_argument('--lookahead', type=int, help='Outstanding product futures (workers..32, default: twice workers)')
            q.add_argument('--no-group-products', dest='group_products', action='store_false',
                           help='Keep original candidate processing order instead of grouping shared products')
            q.add_argument('--plan',type=Path,help='Frozen scan plan (.json or .json.gz); overrides scan parameters'); q.add_argument('--n',type=int,default=5); q.add_argument('--batch',type=int,default=4); q.add_argument('--mode',choices=['weighted','single'],default='weighted'); q.add_argument('--min-valid',type=float,default=.95); q.add_argument('--resume',action='store_true')
    q = sub.add_parser('serve', help='Serve and control the active viewer on loopback')
    q.add_argument('--port', type=int, default=8765)
    q.add_argument('--dataset', action='append', type=Path, default=[])
    q.add_argument('--dataset-root', action='append', type=Path, default=[], help='Discover immediate dataset children of an authorized directory')
    q=sub.add_parser('demo'); q.add_argument('--out',type=Path,required=True)
    q=sub.add_parser('validate'); q.add_argument('--dataset',type=Path,required=True)
    q=sub.add_parser('export'); q.add_argument('--dataset',type=Path,required=True);q.add_argument('--annotations',type=Path,required=True);q.add_argument('--out',type=Path,required=True);q.add_argument('--bands',nargs='+',choices=BANDS,default=['F213']);q.add_argument('--allow-synthetic',action='store_true');q.add_argument('--classes',nargs='+',choices=sorted(CLASS_BY_ID),help='Training class set for class-specific safe background; defaults to eligible classes across dataset')
    q=sub.add_parser('experiment-plan',help='Freeze a randomized review cohort and settings')
    q.add_argument('--dataset',type=Path,action='append',required=True);q.add_argument('--name',required=True);q.add_argument('--seed',type=int,default=42);q.add_argument('--settings',type=Path,required=True);q.add_argument('--out',type=Path,required=True)
    q=sub.add_parser('experiment-score',help='Score recorded observations against a frozen experiment plan')
    q.add_argument('--plan',type=Path,required=True);q.add_argument('--observations',type=Path,required=True);q.add_argument('--out',type=Path,required=True)
    q=sub.add_parser('residual',help='Optional Gaussian PSF matched diagnostic (not line map)'); q.add_argument('--dataset',type=Path,required=True);q.add_argument('--sample',required=True);q.add_argument('--a',choices=BANDS,default='F213');q.add_argument('--b',choices=BANDS,default='F158');q.add_argument('--fwhm-a',type=float,required=True);q.add_argument('--fwhm-b',type=float,required=True);q.add_argument('--alpha',type=float,default=1.);q.add_argument('--offset',type=float,default=0.);q.add_argument('--out',type=Path,required=True)
    a=p.parse_args(argv); logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s')
    try:
        if a.command == 'serve':
            from .live_viewer import serve
            serve(a.port, a.dataset, a.dataset_root)
            return 0
        if a.command=='demo': return 0 if len(demo(a)['samples'])==3 else 2
        if a.command=='validate':return 0 if validate(a.dataset) else 2
        if a.command=='export':export(a);return 0
        if a.command in ('experiment-plan','experiment-score'):
            from .experiments import make_plan, score_plan
            if a.out.exists(): raise ValueError('Output exists; choose a new experiment file')
            result = (make_plan(a.dataset,a.name,a.seed,read_json(a.settings)) if a.command=='experiment-plan'
                      else score_plan(read_json(a.plan),read_json(a.observations)))
            write_json(a.out,result);return 0
        if a.command=='residual':
            from .analysis import match_gaussian,residual
            d=read_json(a.dataset/'dataset.json'); s=next((x for x in d['samples'] if a.sample in (x['sample_id'],x['id'])),None)
            if s is None:raise ValueError('Sample not found')
            bands={b['filter']:b for b in s['bands']}; A,B=bands[a.a],bands[a.b]
            if not A['unit'] or A['unit']!=B['unit']:raise ValueError('Matching known units required')
            target=max(a.fwhm_a,a.fwhm_b)
            def load(b):return np.fromfile(a.dataset/b['layers']['science']['file'],dtype='<f4').reshape(s['height'],s['width'])
            x=match_gaussian(load(A),a.fwhm_a,target);y=match_gaussian(load(B),a.fwhm_b,target);diff,ratio=residual(x,y,a.alpha,a.offset);a.out.parent.mkdir(parents=True,exist_ok=True);np.savez_compressed(a.out,a=x,b=y,difference=diff,ratio=ratio,alpha=a.alpha,offset=a.offset,target_fwhm_px=target,warning='Approximate Gaussian PSF matching; no propagated uncertainty or SNR threshold; broadband residual, not H2 map.');return 0
        if a.command in ('scan','coverage'):
            with logging_redirect_tqdm(): scan(settings(a))
            return 0
        if a.n<1 or not 1<=a.batch<=16 or not 0<a.min_valid<=1:raise ValueError('n >=1, batch 1..16, min-valid in (0,1]')
        if not 1 <= a.workers <= 12:
            p.error('--workers must be between 1 and 12')
        if a.lookahead is not None and not a.workers <= a.lookahead <= 32:
            p.error('--lookahead must be between --workers and 32')
        if a.plan and a.dataset_spec:
            p.error('--plan already contains scan settings. Use --dataset-spec when building a new plan.')
        with logging_redirect_tqdm():
            if a.plan and a.plan.suffix == '.gz':
                with gzip.open(a.plan, 'rt', encoding='utf-8') as stream:
                    plan = json.load(stream)
            else:
                plan = read_json(a.plan) if a.plan else scan(settings(a), a.command == 'benchmark')
            ds = extract(a, plan, Archive())
            return 0 if len(ds['samples']) >= a.n else 2
    except Exception as e:
        # Do not log exception strings from remote clients that can include signed URLs.
        LOG.error('%s: %s',type(e).__name__,str(e) if isinstance(e,ValueError) and 'http' not in str(e) else 'See README troubleshooting; live network or archive/schema operation failed.'); return 1
if __name__=='__main__':sys.exit(main())
