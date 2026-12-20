import csv, json, logging, sys
from importlib.resources import files
from pathlib import Path
from urllib.parse import urlsplit
from tqdm import tqdm
from .config import CATALOGS
from .core import clean, sex, write_json, read_json, slug
LOG=logging.getLogger(__name__)

def obj(id,ra,dec,region,label,source,metadata,group=None,extent=None,role='catalog coordinate'):
    if not (0<=ra<360 and -90<=dec<=90): raise ValueError('Invalid coordinates')
    return dict(id=id,ra=ra,dec=dec,region=region,historical_class=label,source=source,catalog_metadata=metadata,group_id=group or id,extent_arcsec=extent,coordinate_role=role,review='needs_review')
def carina():
    with files('roman_workbench').joinpath('data/carina.csv').open() as f: rows=list(csv.DictReader(f))
    return [obj('Reiter2022:'+r['id'],sex(r['ra'],True),sex(r['dec']), 'carina','outflow_candidate','https://doi.org/10.1093/mnras/stac2820',dict(r,discovery_filter='JWST F470N',coordinate_epoch='J2000 frame; 2022 observations',table=2),group='Carina:'+ (r['driver'] or r['id'])) for r in rows]
def from_csv(path,region):
    with open(path,newline='') as f: rows=list(csv.DictReader(f))
    return [obj(r['id'],float(r['ra_deg']),float(r['dec_deg']),region,r.get('label') or 'unlabeled',r.get('source') or str(path),r,r.get('group_id') or None,float(r['extent_arcsec']) if r.get('extent_arcsec') else None,r.get('coordinate_role') or 'user-supplied coordinate') for r in rows]
def require_full_uwish2_count(count):
    # The CDS table is the published 69-row excerpt; the paper describes ~33,200
    # features. This is a floor for rejecting obvious partial unfiltered results,
    # not certification that a future full-sized response is complete.
    if count < 33000:
        raise RuntimeError(
            f'UWISH2 table D1 returned only {count} unique features; the survey reports '
            '~33,200. VizieR publishes the 69-row excerpt, not the full catalog. '
            'Use --objects with an explicitly vetted catalog/subset and group IDs; '
            'do not treat these results as exhaustive.')

def mirror_servers(config_path=None):
    """Use the benchmark's preferred, qualified HTTPS endpoints in order."""
    if config_path is None:
        project=Path(__file__).resolve().parent.parent/'catalog_mirrors.json'
        installed=Path(sys.prefix)/'share'/'roman-workbench'/'catalog_mirrors.json'
        config_path=project if project.is_file() else installed
    config=read_json(Path(config_path))
    if config.get('schema_version')!=1:
        raise ValueError('Unsupported catalog mirror config schema')
    eligible={m['base_url'] for m in config['mirrors'] if m.get('eligible') and m.get('rank') is not None}
    servers=[]
    for base in config['preferred_endpoints']:
        parsed=urlsplit(base)
        if (base not in eligible or parsed.scheme!='https' or not parsed.hostname
            or parsed.username or parsed.password or parsed.path not in ('','/')
            or parsed.query or parsed.fragment):
            raise ValueError('Preferred catalog mirror must be a qualified HTTPS base URL')
        if parsed.netloc not in servers: servers.append(parsed.netloc)
    if not servers: raise ValueError('No qualified catalog mirrors configured')
    return servers

def get_catalog(name,region,cache,refresh=False,mirror_config=None):
    if name=='carina': return carina()
    spec=CATALOGS[name]; p=Path(cache)/('catalog_'+name+'.json')
    if p.exists() and not refresh:
        cached=read_json(p)
        if name=='uwish2':
            require_full_uwish2_count(len({o.get('catalog_metadata',{}).get('row',{}).get('UWISH2') for o in cached} - {None,''}))
        return [dict(o,region=region) for o in cached]
    from astroquery.vizier import Vizier
    from astroquery.query import cache_conf
    servers=mirror_servers(mirror_config)
    errors=[]
    for server in servers:
        try:
            v=Vizier(columns=['**','_RAJ2000','_DEJ2000'],row_limit=-1,
                     vizier_server=server,timeout=120)
            with tqdm(total=1, desc=f'Fetch {name} catalog ({server})', unit='query', disable=None) as progress:
                with cache_conf.set_temp('cache_active',False):
                    tables=v.get_catalogs(spec['table'])
                progress.update(1)
            out,failures=parse_catalog_tables(name,region,spec,tables)
        except Exception as exc:
            # Try another qualified mirror on retrieval or validation failure.
            # Avoid logging exception URLs or bodies.
            LOG.warning('Catalog %s: %s failed (%s)',name,server,type(exc).__name__)
            errors.append((server,exc))
            continue
        LOG.info('%s: %d objects, %d rejected rows, mirror %s',name,len(out),failures,server)
        write_json(p,out)
        return out
    detail='; '.join(f'{server}: {type(exc).__name__}' for server,exc in errors)
    # Preserve actionable UWISH2 completeness diagnostic without logging raw HTTP errors.
    if name=='uwish2':
        for _,exc in reversed(errors):
            if isinstance(exc,RuntimeError) and str(exc).startswith(('UWISH2 table D1','Expected only UWISH2')):
                raise RuntimeError(f'{exc} (all configured mirrors failed: {detail})') from None
    raise RuntimeError(f'No usable {name} catalog from configured mirrors ({detail})') from None

def parse_catalog_tables(name,region,spec,tables):
    from astropy.coordinates import SkyCoord
    import astropy.units as u
    if name=='uwish2':
        if len(tables)!=1 or 'UWISH2' not in tables[0].colnames:
            raise RuntimeError('Expected only UWISH2 feature table D1, not PN or image tables')
        require_full_uwish2_count(len({str(v).strip() for v in tables[0]['UWISH2']} - {'','--'}))
    out=[]; failures=0
    for tab in tables:
        cols=tab.colnames; desc={k:{'unit':str(tab[k].unit or ''),'description':str(tab[k].description or '')} for k in cols}
        for row in tqdm(tab, desc=f'Parse {name} catalog', unit='row', disable=None, delay=0.5):
            r={k:clean(row[k]) for k in cols}
            try:
                if r.get('_RAJ2000') is not None and r.get('_DEJ2000') is not None:
                    c=SkyCoord(float(r['_RAJ2000']),float(r['_DEJ2000']),unit='deg')
                elif r.get('RAJ2000') is not None and r.get('DEJ2000') is not None:
                    a,b=r['RAJ2000'],r['DEJ2000']; unit=tab['RAJ2000'].unit
                    if isinstance(a,str) and (':' in a or ' ' in a): c=SkyCoord(a.strip('()'),str(b).strip('()'),unit=(u.hourangle,u.deg))
                    else: c=SkyCoord(float(a),float(b),unit=(unit or u.deg,tab['DEJ2000'].unit or u.deg))
                elif r.get('RAdeg') is not None and r.get('DEdeg') is not None: c=SkyCoord(float(r['RAdeg']),float(r['DEdeg']),unit='deg')
                else: raise ValueError('No supported coordinate columns')
                idparts=['%s=%s'%(k,r[k]) for k in spec['ids'] if r.get(k) not in (None,'','-','?')]
                ident=';'.join(idparts) if idparts else f'{c.ra.deg:.8f},{c.dec.deg:.8f}'
                id=f'{name}:{tab.meta.get("name",spec["table"])}:{ident}'
                extent=None
                # Only interpret documented angular units. Avoid guessing physical lengths.
                if name=='orion':
                    for k in ('L','Length','Ljet'):
                        if r.get(k) is not None and tab[k].unit and tab[k].unit.is_equivalent(u.arcsec):
                            extent=float((float(r[k])*tab[k].unit).to_value(u.arcsec)); break
                out.append(obj(id,float(c.ra.deg),float(c.dec.deg),region,spec['class'],spec['source'],{'row':r,'columns':desc,'table':tab.meta.get('name',spec['table'])},extent=extent,role=spec['coordinate_role']))
            except (ValueError,TypeError,KeyError,IndexError) as e: failures+=1
    out=list({o['id']:o for o in out}.values())
    if name=='uwish2': require_full_uwish2_count(len({o['catalog_metadata']['row'].get('UWISH2') for o in out} - {None,''}))
    if not out: raise RuntimeError(f'No usable coordinates in {spec["table"]}; inspect VizieR columns or use --objects CSV')
    return out,failures

def hops99():
    # Published HOPS 99 coordinate; CARMA-NRO Orion survey, doi:10.3847/1538-4357/ab86a9.
    return obj('benchmark:HOPS 99',sex('05:34:29.50',True),sex('-04:55:30.72'),'orion','outflow_candidate','https://science.nasa.gov/missions/roman-space-telescope/nasas-roman-image-of-orion-nebula-showcases-widespread-star-birth/',{'name':'HOPS 99','coordinate_source':'https://doi.org/10.3847/1538-4357/ab86a9','coordinate_frame':'J2000'},role='driving protostar')
