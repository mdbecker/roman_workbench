"""Offline exposure/exclusion index for future controlled evaluation, not a truth catalog.

Build: python -m roman_workbench.exclusion --root . --out runs/23_evaluation_exclusion
"""
import argparse
import collections
import hashlib
import json
import math
import re
from pathlib import Path

import numpy as np
from astropy.wcs import WCS

def read(p):
    return json.loads(p.read_text())

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def norm(s):
    return re.sub(r'\s+', ' ', str(s).strip()).casefold()

def token(prefix,value):
    return prefix+':'+norm(value)

def numbers(s, prefix):
    """Explicit prefix and slash abbreviations, e.g. SMZ11/13 or HH 541/882."""
    found=[]
    for m in re.finditer(r'(?<![A-Za-z])'+prefix+r'\s*=?\s*(\d+(?:\s*\?\s*)?(?:\s*/\s*\d+\s*\??)*)',str(s),re.I):
        found.extend(int(n) for n in re.findall(r'\d+',m[1]))
    return found

def aliases(obj):
    """Conservative catalog association keys; alias matches do not prove shared physics."""
    m=obj.get('catalog_metadata') or {}; keys=set()
    for field in ('id','group_id'):
        if obj.get(field):keys.add(token(field,obj[field]))
    if m.get('SMZ'):
        prefix='dfs' if m.get('n_SMZ')=='N' else 'smz'
        for field in ('SMZ','SMZ2'):
            if str(m.get(field,'')).isdigit():keys.add(token(prefix,int(m[field])))
        for n in numbers(m.get('Outflow',''),'HH'):keys.add(token('hh',n))
        for n in numbers('HH '+str(m.get('HH','')),'HH'):keys.add(token('hh',n))
    if m.get('MHO') and str(m['MHO']).isdigit():keys.add(token('mho',int(m['MHO'])))
    for field in ('id','ONames','HH'):
        value=m.get(field,'')
        for prefix in ('MHO','SMZ','DFS','HH','HOPS'):
            for n in numbers(value,prefix):keys.add(token(prefix.lower(),n))
    if m.get('driver'):keys.add(token('carina-driver',m['driver']))
    if m.get('PNG'):keys.add(token('pn-png',m['PNG']))
    if m.get('Name') and m.get('PNG'):keys.add(token('pn-name',str(m['Name']).replace('~',' ')))
    if m.get('[OW94]'):keys.add(token('orion-proplyd',m['[OW94]']))
    if 'proplyds:' in str(obj.get('id','')) and m.get('Name'):keys.add(token('orion-proplyd',m['Name']))
    for n in numbers(m.get('name',''),'HOPS'):keys.add(token('hops',n))
    for n in numbers(obj.get('id',''),'MHO'):keys.add(token('mho',n))
    return sorted(keys)

def unit(ra,dec):
    a,b=np.deg2rad([ra,dec]);return np.array([np.cos(b)*np.cos(a),np.cos(b)*np.sin(a),np.sin(b)])

def angle(a,b):
    return float(np.rad2deg(np.arctan2(np.linalg.norm(np.cross(a,b)),np.dot(a,b)))*3600)

def coord(v):
    v=np.array(v); v=v/np.linalg.norm(v)
    return [float(np.rad2deg(np.arctan2(v[1],v[0]))%360),float(np.rad2deg(np.arcsin(v[2])))]

def footprint(sample):
    """Undistorted TAN pixel-edge quadrilateral: exact great-circle edges."""
    header=sample['wcs']['fits_header']; w=WCS(header)
    if list(w.wcs.ctype)!=['RA---TAN','DEC--TAN'] or w.has_distortion or w.wcs.radesys!='ICRS':
        raise ValueError('Non-TAN or distorted WCS requires conservative manual footprint')
    width,height=int(sample['width']),int(sample['height'])
    if width<=0 or height<=0:raise ValueError('Invalid dimensions')
    xy=[[-.5,-.5],[width-.5,-.5],[width-.5,height-.5],[-.5,height-.5]]
    corners=np.asarray(w.all_pix2world(xy,0)).tolist()
    center=np.asarray(w.all_pix2world([[(width-1)/2,(height-1)/2]],0))[0].tolist()
    if not np.isfinite(np.array([center,*corners])).all():raise ValueError('Nonfinite WCS')
    return {'center_radec':center,'corners_radec':corners,'cap_radius_arcsec':max(angle(unit(*center),unit(*p)) for p in corners),'width':width,'height':height,'wcs_header':header}

def tangent(points, origin):
    origin=np.asarray(origin)/np.linalg.norm(origin)
    axis=np.array([0.,0.,1.]) if abs(origin[2])<.99 else np.array([1.,0.,0.])
    east=np.cross(axis,origin);east/=np.linalg.norm(east);north=np.cross(origin,east)
    arr=np.asarray(points); den=arr@origin
    if np.any(den<=0):raise ValueError('Shared TAN hemisphere unavailable')
    return np.column_stack((arr@east/den,arr@north/den))

def intersects(a,b):
    """Closed convex polygons: touching edges count as overlap; no RA-wrap assumption."""
    ca,cb=unit(*a['center_radec']),unit(*b['center_radec'])
    if angle(ca,cb)>a['cap_radius_arcsec']+b['cap_radius_arcsec']+1e-6:return False
    orig=ca+cb
    p=tangent([unit(*x) for x in a['corners_radec']],orig)
    q=tangent([unit(*x) for x in b['corners_radec']],orig)
    for poly in (p,q):
        for edge in np.roll(poly,-1,axis=0)-poly:
            n=np.array([-edge[1],edge[0]]);n/=np.linalg.norm(n)
            if max(p@n)<min(q@n)-1e-12 or max(q@n)<min(p@n)-1e-12:return False
    return True

def contains(fp, point):
    c=unit(*fp['center_radec']);v=unit(*point)
    if angle(c,v)>fp['cap_radius_arcsec']+1e-6:return False
    p=tangent([unit(*x) for x in fp['corners_radec']],c); x=tangent([v],c)[0]
    edges=np.roll(p,-1,axis=0)-p; delta=x-p
    cross=edges[:,0]*delta[:,1]-edges[:,1]*delta[:,0]
    return bool(np.all(cross>=-1e-12) or np.all(cross<=1e-12))

def extent(obj):
    try:
        value=float(obj.get('extent_arcsec') or 0)
        return value if math.isfinite(value) and value>0 else None
    except (ValueError,TypeError):return None

def screen(index,candidate,proposed_footprint):
    """Conservative known exposure screen, NOT admission/independent truth.

    Requires actual/proposed TAN footprint and source catalog record (with metadata).
    Returns reasons; no known blocker is not proof of disjointness.
    """
    keys=set(aliases(candidate)); matches=[]
    for key in sorted(keys & set(index['blocked_aliases'])):
        matches.append({'reason':'catalog_or_group_association','alias':key,'association_component':index['blocked_aliases'][key]})
    c=unit(*proposed_footprint['center_radec']);r=proposed_footprint['cap_radius_arcsec']
    rad=extent(candidate)
    reference=unit(float(candidate['ra']),float(candidate['dec'])) if candidate.get('ra') is not None and candidate.get('dec') is not None else None
    if reference is None:matches.append({'reason':'missing_candidate_reference_coordinates'})
    # Project recorded full extent as radius about catalog reference, not offset parent center.
    for f in index['footprints']:
        fp=f['footprint'];sep=angle(c,unit(*fp['center_radec']))
        if intersects(proposed_footprint,fp):matches.append({'reason':'pixel_footprint_intersection','footprint_id':f['footprint_id']})
        elif reference is not None and contains(fp,coord(reference)):matches.append({'reason':'candidate_reference_in_exposed_parent','footprint_id':f['footprint_id']})
        elif rad and reference is not None and angle(reference,unit(*fp['center_radec']))<=fp['cap_radius_arcsec']+rad:matches.append({'reason':'possible_candidate_extent_overlap','footprint_id':f['footprint_id']})
    for record in index['blocked_catalog_records']:
        er=record.get('extent_arcsec')
        if er and (angle(c,unit(*record['radec']))<=r+er or (reference is not None and angle(reference,unit(*record['radec']))<=er+(rad or 0))):
            matches.append({'reason':'possible_reviewed_system_extent_overlap','catalog_id':record['id']})
    for f in index['context_exposures']:
        if angle(c,unit(*f['center_radec']))<=r+f['cap_radius_arcsec'] or (reference is not None and angle(reference,unit(*f['center_radec']))<=f['cap_radius_arcsec']+(rad or 0)):
            matches.append({'reason':'approximate_public_mosaic_context_hold','context_id':f['context_id']})
    return {'status':'blocked_or_manual_hold' if matches else 'no_known_blocker_requires_adjudication','reasons':matches,'extent_known':rad is not None}

def catalog_objects(root):
    catalog={}; paths=[]
    for p in sorted((root/'runs').glob('*/scan.json')):
        data=read(p);paths.append(p)
        for o in data.get('objects',[]):
            if not o.get('id') or o.get('ra') is None or o.get('dec') is None:continue
            rec=catalog.setdefault(o['id'],{'id':o['id'],'radec':[float(o['ra']),float(o['dec'])],'extent_arcsec':extent(o),'aliases':[],'sources':[],'coordinate_role':o.get('coordinate_role')})
            if angle(unit(*rec['radec']),unit(float(o['ra']),float(o['dec'])))>.01:
                raise ValueError('Conflicting catalog coordinates for '+o['id'])
            rec['aliases']=sorted(set(rec['aliases'])|set(aliases(o)));rec['sources'].append(str(p.relative_to(root)))
    return catalog,paths

def build_index(root):
    root=Path(root).resolve();paths=sorted(set(root.glob('runs/**/dataset.json'))|set(root.glob('benchmarks/**/dataset.json'))|set(root.glob('demo/**/dataset.json')))
    catalog,scan_paths=catalog_objects(root);source_paths=set(paths+scan_paths)
    inventory=[]; fields=[]; shapes=[]; candidates=[]; fprints={}; review_count=0
    for p in paths:
        d=read(p);run=str(p.parent.relative_to(root));rv=p.parent/'reviews.json';rev=read(rv) if rv.exists() else {}
        if rv.exists():source_paths.add(rv)
        inventory.append({'path':run,'dataset_id':d['dataset_id'],'kind':d.get('dataset_kind'),'accepted':len(d['samples']),'saved_reviews':len(rev.get('annotations',{})),'policy':'exclude_real_accepted' if d.get('dataset_kind')=='roman' else 'synthetic_not_sky'})
        if d.get('dataset_kind')!='roman':continue
        if rev and rev['dataset_id']!=d['dataset_id']:raise ValueError('Review dataset mismatch '+run)
        samples={s['sample_id']:s for s in d['samples']}; an=rev.get('annotations',{})
        if not set(an)<=set(samples):raise ValueError('Review refers to missing sample '+run)
        for sid,s in samples.items():
            fp=footprint(s);key=json.dumps(fp['corners_radec'],sort_keys=True,separators=(',',':'));fid='fp-'+hashlib.sha256(key.encode()).hexdigest()[:16]
            field_id=run+'/'+sid
            f=fprints.setdefault(fid,{'footprint_id':fid,'footprint':fp,'field_ids':[]});f['field_ids'].append(field_id)
            keys=aliases(s)
            rec=catalog.setdefault(s['id'],{'id':s['id'],'radec':[s['ra'],s['dec']],'extent_arcsec':extent(s),'aliases':[],'sources':[],'coordinate_role':s.get('coordinate_role')})
            if angle(unit(*rec['radec']),unit(s['ra'],s['dec']))>.01:raise ValueError('Manifest/catalog coordinate conflict '+s['id'])
            rec['aliases']=sorted(set(rec['aliases'])|set(keys));rec['sources'].append(str(p.relative_to(root)))
            a=an.get(sid);review_count+=a is not None
            fields.append({'field_id':field_id,'run':run,'dataset_id':d['dataset_id'],'sample_id':sid,'catalog_id':s['id'],'group_id':s['group_id'],'split':s['split'],'region':s['region'],'center_radec':[s['ra'],s['dec']],'extent_arcsec':extent(s),'aliases':keys,'footprint_id':fid,'exposure_status':'saved_review' if a is not None else 'acquired_exposure_unverified','visibility':a.get('visibility') if a is not None else None,'bands':[b['filter'] for b in s['bands']]})
            for sh in (a or {}).get('shapes',[]):
                sky=sh.get('sky_points')
                if not sky:sky=WCS(s['wcs']['fits_header']).all_pix2world(sh['points'],0).tolist()
                shapes.append({'field_id':field_id,'review_id':sh.get('review_id'),'kind':sh['kind'],'label':sh.get('label'),'eligibility':sh.get('eligibility','legacy'),'association':sh.get('association'),'candidate_id':sh.get('candidate_id'),'sky_points':sky,'parent_points':sh['points']})
        for c in rev.get('candidates',[]):
            if c['source'] not in samples:raise ValueError('Unresolved candidate '+c['id'])
            candidates.append({'field_id':run+'/'+c['source'],'candidate_id':c['id'],'group_id':c['group_id'],'label':c['label'],'radec':[c['ra_deg'],c['dec_deg']]})
    footprints=sorted(fprints.values(),key=lambda r:r['footprint_id'])
    # Catalog centers inside any acquired parent are exposure seeds, not detections.
    records=list(catalog.values()); xyz=np.array([unit(*r['radec']) for r in records])
    seed_reasons=collections.defaultdict(set)
    for f in fields:seed_reasons[f['catalog_id']].add('acquired_target:'+f['field_id'])
    for fp in footprints:
        geom=fp['footprint']; c=unit(*geom['center_radec']); rad=geom['cap_radius_arcsec']
        # Vectorized conservative spherical cap, followed by exact containment.
        ids=np.flatnonzero(xyz@c>=math.cos(math.radians((rad+1e-5)/3600)))
        for i in ids:
            if contains(geom,records[i]['radec']):seed_reasons[records[i]['id']].add('catalog_position_inside:'+fp['footprint_id'])
    # Connected components of explicit catalog association tokens, including uncertain
    # aliases. They are leakage-risk groups, never asserted physical equivalence.
    token_to_ids=collections.defaultdict(set)
    for o in records:
        for key in o['aliases']:token_to_ids[key].add(o['id'])
    seen=set(); components=[];blocked_aliases={};blocked=[]
    for rid in sorted(seed_reasons):
        if rid in seen:continue
        stack=[rid];members=set();keys=set()
        while stack:
            i=stack.pop()
            if i in members:continue
            members.add(i)
            for key in catalog[i]['aliases']:
                keys.add(key);stack.extend(token_to_ids[key]-members)
        seen.update(members);cid='assoc-'+hashlib.sha256('\n'.join(sorted(members)).encode()).hexdigest()[:16]
        components.append({'component_id':cid,'catalog_ids':sorted(members),'seed_ids':sorted(members&seed_reasons.keys()),'aliases':sorted(keys),'interpretation':'conservative possible association; not verified physical identity'})
        blocked_aliases.update({k:cid for k in keys})
        for i in sorted(members):blocked.append({**catalog[i],'component_id':cid,'exposure_reasons':sorted(seed_reasons[i]) or ['catalog_association_to_exposed_record']})
    # Press color calibration used public overview and DZI crops. Native parents
    # already covered; mark the larger public image as an approximate context hold.
    contexts=[]
    coords_path=root/'runs/21_orion_press_color/registration/mosaic_coords.json'
    press_reports=[root/'runs/21_orion_press_color/report.md',root/'runs/21_orion_press_color/registration/README.md',root/'runs/22_orion_press_refinement/report.md']
    if coords_path.exists():
        source_paths.update([coords_path,*[p for p in press_reports if p.exists()]])
        coords=read(coords_path);orion=[s for s in fields if s['run']=='runs/20_orion_prospective']; by_id={s['catalog_id'].rsplit('=',1)[1]:s for s in orion}
        ids=sorted(set(coords)&set(by_id));assert len(ids)==20
        center=unit(*by_id[ids[0]]['center_radec']); tangent_xy=tangent([unit(*by_id[i]['center_radec']) for i in ids],center)
        xy=np.array([coords[i]['xy'] for i in ids]); fit=np.linalg.lstsq(np.column_stack([xy,np.ones(len(xy))]),tangent_xy,rcond=None)[0]
        # Invert using same tangent basis. Approximate visualization footprint only.
        axis=np.array([0.,0.,1.]) if abs(center[2])<.99 else np.array([1.,0.,0.]);east=np.cross(axis,center);east/=np.linalg.norm(east);north=np.cross(center,east)
        def sky(pt):
            x,y=np.r_[pt,1.]@fit;return coord(center+x*east+y*north)
        corners=[sky(p) for p in [[-.5,-.5],[6694.5,-.5],[6694.5,6999.5],[-.5,6999.5]]];mid=sky([3347.,3499.5]);res=max(angle(unit(*sky(coords[i]['xy'])),unit(*by_id[i]['center_radec'])) for i in ids)
        contexts.append({'context_id':'orion-public-press-overview','center_radec':mid,'approximate_corners_radec':corners,'cap_radius_arcsec':max(angle(unit(*mid),unit(*p)) for p in corners)+120.,'fit_max_residual_arcsec':res,'margin_arcsec':120.,'policy':'manual hold in approximate enclosing cap; not calibrated WCS or proof of full visual inspection; public overview and screenshots used for development color fit','reference_paths':[str(p.relative_to(root)) for p in [coords_path,*press_reports]]})
    pairs=[]
    for i,a in enumerate(footprints):
        for b in footprints[:i]:
            if intersects(a['footprint'],b['footprint']):pairs.append([a['footprint_id'],b['footprint_id']])
    return {'schema_version':1,'policy':'All real accepted parents conservatively blocked (including benchmark-only acquisition); synthetic and metadata-only unaccepted plans are not observations. Catalog association is a risk flag, not truth. No known blocker requires further physical adjudication. Unknown extents and unmapped aliases remain unresolved.','inventory':inventory,'fields':fields,'footprints':footprints,'overlapping_distinct_footprints':pairs,'review_geometries':shapes,'candidate_markers':candidates,'catalog_records':records,'association_components':components,'blocked_catalog_records':blocked,'blocked_aliases':blocked_aliases,'context_exposures':contexts,'source_sha256':{str(p.relative_to(root)):sha(p) for p in sorted(source_paths)},'counts':{'real_accepted_parent_records':len(fields),'saved_review_records':review_count,'acquired_unverified_records':len(fields)-review_count,'unique_pixel_footprints':len(footprints),'catalog_records':len(records),'blocked_catalog_records':len(blocked),'association_components':len(components),'review_geometries':len(shapes),'candidate_records':len(candidates),'overlap_pairs_distinct_footprints':len(pairs)}}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--out',type=Path,required=True);args=p.parse_args()
    idx=build_index(args.root);args.out.mkdir(parents=True,exist_ok=False)
    (args.out/'exclusion-index.json').write_text(json.dumps(idx,indent=2,allow_nan=False)+'\n')
    print(json.dumps(idx['counts'],indent=2))
if __name__=='__main__':main()
