"""Metadata-first archive adapter. No signed URLs persisted. Prompt L3 only."""
import csv, hashlib, io, logging, re, time, warnings
from math import ceil
from pathlib import Path
from contextlib import contextmanager
from urllib.parse import urlsplit
import numpy as np
from tqdm import tqdm
from .core import clean, write_json, read_json, angular_sep, now
from .config import REGIONS
LOG=logging.getLogger(__name__)
PROMPT=re.compile(r'r(\d{5})_p_v(\d{14})_([^_]+)_(f\d{3})_coadd\.asdf$',re.I)

def parse_product(uri):
    name=urlsplit(uri).path.rsplit('/',1)[-1]; m=PROMPT.fullmatch(name)
    if not m: return None
    p,v,cell,band=m.groups(); return dict(uri=uri.split('?')[0],name=name,program=int(p),visit=p+v,skycell=cell,band=band.upper())
def archive_scope(region, dataset_spec):
    if dataset_spec is None:
        return REGIONS[region], region
    visit_source = dataset_spec.get('visit_url', '')
    source_key = hashlib.sha256(visit_source.encode()).hexdigest()[:12]
    return dataset_spec, f"program_{dataset_spec['program']}_{source_key}"


def visit_list(region,cache,local=None,refresh=False,*,dataset_spec=None):
    spec, key = archive_scope(region, dataset_spec)
    path=Path(cache)/f'{key}_visits.csv'
    if local: raw=Path(local).read_text()
    elif path.exists() and not refresh and (dataset_spec is None or spec.get('visit_url')): raw=path.read_text()
    elif spec.get('visit_url'):
        import requests
        with tqdm(total=1, desc=f'Fetch {region} visit list', unit='file', disable=None) as progress:
            r=requests.get(spec['visit_url'],timeout=60); r.raise_for_status(); raw=r.text
            progress.update(1)
    else: return {}
    rows=list(csv.DictReader(io.StringIO(raw.lstrip('\ufeff')))); result={}
    for r in rows:
        vid=str(r.get('visit_id','')).strip()
        if not re.fullmatch(r'\d{19}',vid): continue
        if int(vid[:5])!=spec['program']: continue
        if r.get('exposure_type') and 'IMAGE' not in r['exposure_type'].upper(): continue
        result[vid]=r
    if not result: raise RuntimeError('No valid 19-digit visit identifiers for region in official CSV. Supply --visits CSV from RDox.')
    if dataset_spec is None or not local:
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(raw)
    return result

def product_candidate(p,o,half_diagonal_deg):
    # Conservative circumscribed footprint test. Exact WCS/weight coverage is established at extraction.
    if p.get('footprint_circle'):
        a,b,r=p['footprint_circle']; return angular_sep(o['ra'],o['dec'],a,b)<=r+half_diagonal_deg
    v=p.get('visit_metadata',{})
    try: return angular_sep(o['ra'],o['dec'],float(v['wfi_cen_ra']),float(v['wfi_cen_dec']))<=.8+half_diagonal_deg
    except (KeyError,ValueError,TypeError): return True

def circle_from_stcs(value):
    if not isinstance(value,str): return None
    v=value.strip().upper(); num=re.findall(r'[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][-+]?\d+)?',v); a=np.array([float(i) for i in num]);
    if 'CIRCLE' in v and len(a)==3 and a[2]>=0: return a.tolist()
    if not v.startswith('POLYGON') or len(a)<6 or len(a)%2: return None
    a=a.reshape(-1,2); r,d=np.deg2rad(a).T; vec=np.array([np.cos(d)*np.cos(r),np.cos(d)*np.sin(r),np.sin(d)]).mean(axis=1); norm=np.linalg.norm(vec)
    if norm<.5: return None
    vec/=norm; ra=np.rad2deg(np.arctan2(vec[1],vec[0]))%360; dec=np.rad2deg(np.arcsin(vec[2])); rad=max(angular_sep(ra,dec,*xy) for xy in a)
    return [float(ra),float(dec),rad+.001]

class Archive:
    def __init__(self):
        from astroquery.mast import MastMissions
        self.mast=MastMissions(mission='roman_wfi')
        if not hasattr(self.mast,'get_product'): raise RuntimeError('Install Astroquery >=0.4.12 (or official MAST beta if needed).')

    def _program_rows(self, program, *, commissioning=True):
        from astropy.table import Table, vstack
        from astroquery.exceptions import MaxResultsWarning

        page_size = 5000
        pages = []
        offset = 0
        filters = {'program': program}
        if commissioning:
            filters['program_category'] = 'COM'
        LOG.info('Counting MAST datasets for program %d', program)
        try:
            row_count = self.mast.query_criteria(**filters, count_only=True)
            total_pages = max(1, ceil(row_count / page_size))
        except Exception:
            LOG.info('MAST dataset count unavailable for program %d. Reporting pages fetched.', program)
            total_pages = None
        with tqdm(total=total_pages, desc=f'MAST program {program} datasets', unit='page', disable=None) as progress:
            while True:
                with warnings.catch_warnings():
                    # A full page is expected. Fetch the next page before using the results.
                    warnings.simplefilter('ignore', MaxResultsWarning)
                    page = self.mast.query_criteria(
                        **filters,
                        sort_by=self.mast.get_dataset_kwd(), limit=page_size, offset=offset,
                    )
                # Count and data requests can see different archive states.
                # Keep paging until the archive returns a short page.
                last_page = len(page) < page_size
                if progress.total is not None:
                    completed = progress.n + 1
                    if last_page:
                        progress.total = completed
                    elif completed >= progress.total:
                        progress.total = completed + 1
                progress.update()
                if len(page):
                    pages.append(page)
                if last_page:
                    break
                offset += len(page)
        return vstack(pages, metadata_conflicts='silent') if pages else Table()

    def products(self,region,objects,visits,cache,refresh=False,*,dataset_spec=None):
        spec, key = archive_scope(region, dataset_spec)
        spatial = dataset_spec is None and region == 'plane'
        path=Path(cache)/f'{key}_products.json'
        if path.exists() and not refresh and not spatial:
            prev=read_json(path)
            if prev.get('paginated') is True and prev.get('visit_ids')==sorted(visits): return prev['products']
        # Commissioning uses program-level searches. The plane uses spatial searches.
        if spatial:
            import astropy.units as u
            from astropy.coordinates import SkyCoord
            from astropy.table import vstack
            tables=[]
            for o in tqdm(objects, desc='Query sky positions', unit='object', disable=None):
                t=self.mast.query_region(SkyCoord(o['ra'],o['dec'],unit='deg'),radius=10*u.arcmin,program=spec['program']);
                if len(t): tables.append(t)
            if not tables: return []
            rows=vstack(tables,metadata_conflicts='silent')
        else: rows=self._program_rows(spec['program'], commissioning=dataset_spec is None)
        if not len(rows): return []
        key=self.mast.get_dataset_kwd()
        if key not in rows.colnames: raise RuntimeError(f'No dataset key {key}; got {rows.colnames}')
        md={}
        for row in rows:
            ident=str(row[key]); meta={k:clean(row[k]) for k in rows.colnames}
            # Skycell datasets contain the prompt subset name. Avoid asking for all detector products.
            if re.search(r'_p_v\d{14}_',ident,re.I):
                m=re.search(r'r(\d{5})_p_v(\d{14})_',ident,re.I)
                if visits and m and m.group(1)+m.group(2) not in visits: continue
                md[ident]=meta
        if not md:
            raise RuntimeError('No prompt skycell dataset identifiers in metadata. Inspect MAST Show API Query; archive schema may have changed. No detector files downloaded.')
        LOG.info('%s: %d skycell datasets',region,len(md)); products={}; ids=list(md)
        for i in tqdm(range(0, len(ids), 100), desc='Fetch MAST product lists', unit='batch', disable=None):
            batch=ids[i:i+100]; tab=self.mast.get_unique_product_list(batch)
            if 'uri' not in tab.colnames: raise RuntimeError(f'MAST product list has no uri: {tab.colnames}')
            for row in tab:
                p=parse_product(str(row['uri']))
                if not p or p['program']!=spec['program'] or (visits and p['visit'] not in visits): continue
                match=next((k for k in batch if p['name'].lower().startswith(k.lower().removesuffix('.asdf'))),None)
                meta=md.get(match,{})
                footprint=next((circle_from_stcs(v) for k,v in meta.items() if k.lower() in ('s_region','footprint','region','sky_region') and circle_from_stcs(v)),None)
                p.update(visit_metadata=visits.get(p['visit'],{}),archive_metadata=meta,product_metadata={k:clean(row[k]) for k in tab.colnames},footprint_circle=footprint)
                products[p['uri']]=p
        out=sorted(products.values(),key=lambda p:(p['band'],p['visit'],p['skycell'],p['uri']))
        write_json(path,{'retrieved_utc':now(),'visit_ids':sorted(visits),'paginated':not spatial,'products':out}); return out
    @contextmanager
    def open(self,uri):
        # Registers the Roman ASDF extension; Astroquery handles remote URL and credentials.
        import roman_datamodels
        if Path(uri).is_file():
            import asdf
            af=asdf.open(uri)
        else:
            af=self.mast.get_product(uri)
        try: yield af.tree
        finally: af.close()

def scan_objects(objects,products,size,scale,required,requested):
    half=size*scale/3600/np.sqrt(2)
    result=[]
    for o in tqdm(objects, desc='Match coverage', unit='object', disable=None, delay=0.5):
        choices=[p['uri'] for p in products if p['band'] in requested and product_candidate(p,o,half)]
        choice_set=set(choices); bands=sorted({p['band'] for p in products if p['uri'] in choice_set})
        result.append(dict(o,candidate_products=choices,candidate_bands=bands,status='candidate' if set(required)<=set(bands) else 'missing_required_metadata',coverage_status='metadata only; WCS and pixel validity not yet checked'))
    return result


def products_from_csv(path,region,visits,*,dataset_spec=None):
    spec, _ = archive_scope(region, dataset_spec)
    """Manual product-list fallback. CSV contains uri and optional s_region."""
    with open(path,newline='') as f: rows=list(csv.DictReader(f))
    out={}
    for row in rows:
        uri=row.get('uri') or row.get('product_uri') or row.get('dataURI')
        if not uri:continue
        p=parse_product(uri)
        if not p or p['program']!=spec['program'] or (visits and p['visit'] not in visits):continue
        p.update(visit_metadata=visits.get(p['visit'],{}),product_metadata=row,archive_metadata={},footprint_circle=circle_from_stcs(row.get('s_region')))
        out[p['uri']]=p
    if not out:raise ValueError('No eligible prompt L3 coadd products in supplied CSV')
    return list(out.values())
