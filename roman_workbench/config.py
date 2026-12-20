import json
import re
from urllib.parse import urlsplit


BANDS = {'F062':.620,'F087':.87,'F106':1.06,'F129':1.29,'F146':1.46,'F158':1.58,'F184':1.842,'F213':2.1255}
DOC='https://roman-docs.stsci.edu/roman-news-hub/roman-commissioning-datasets'
REGIONS = {
 'orion': {'program':1083,'visit_url':'https://roman-docs.stsci.edu/files/278176851/278176868/1/1796739026650/visits_C.csv','catalogs':['orion'],'bands':['F062','F106','F146','F158','F213'],'quality':'Commissioning; before final focus; 0.1 Hz attitude oscillation; 2026-10-08.','split':'development'},
 'carina': {'program':1059,'visit_url':'https://roman-docs.stsci.edu/files/278176851/278176865/1/1796739026561/visits_F.csv','catalogs':['carina'],'bands':list(BANDS),'quality':'Commissioning; final focus; check visit-specific guiding and PSF. JWST labels selected primarily at 4.7 microns.','split':'regional_holdout'},
 'center': {'program':1054,'visit_url':'https://roman-docs.stsci.edu/files/278176851/278176869/1/1796739026683/visits_B.csv','catalogs':['pn'],'bands':['F062','F106','F129','F158','F184','F213'],'quality':'Commissioning; mixed focus; use dataset B visit CSV explicitly.','split':'development'},
 'plane': {'program':1430,'visit_url':None,'catalogs':['uwish2'],'bands':list(BANDS),'quality':'Science survey; inspect archive for actual available filters. First epoch prioritizes F129/F213.','split':'unassigned'},
}
CATALOGS={
 'orion': {'table':'J/A+A/496/153/H2jets','class':'outflow_candidate','ids':['SMZ','DFS','MHO'],'source':'https://vizier.cds.unistra.fr/viz-bin/VizieR?-source=J/A+A/496/153/H2jets','coordinate_role':'historical flow/source position; verify in paper'},
 'proplyds': {'table':'J/AJ/136/2136','class':'circumstellar_candidate','ids':['ID','Name','Proplyd','Seq'],'source':'https://vizier.cds.unistra.fr/viz-bin/VizieR?-source=J/AJ/136/2136','coordinate_role':'catalog object'},
 'mho': {'table':'J/A+A/511/A24','class':'outflow_feature_candidate','ids':['MHO'],'source':'https://doi.org/10.1051/0004-6361/200913561','coordinate_role':'emission feature, not necessarily physical system'},
 'pn': {'table':'J/ApJS/266/34','class':'planetary_nebula_candidate','ids':['PNG','Name','PN','ID'],'source':'https://vizier.cds.unistra.fr/viz-bin/VizieR?-source=J/ApJS/266/34','coordinate_role':'catalog position; verify classification'},
 'uwish2': {'table':'J/MNRAS/454/2586/tabled1','class':'extended_emission_candidate','ids':['UWISH2'],'source':'https://vizier.cds.unistra.fr/viz-bin/VizieR?-source=J/MNRAS/454/2586','coordinate_role':'extended emission feature; verify grouping and class'},
}


def load_dataset_spec(path):
    with path.open(encoding='utf-8') as file:
        spec = json.load(file)
    if not isinstance(spec, dict) or spec.get('schema_version') != 1:
        raise ValueError('Expected a dataset spec with schema_version 1')
    if not isinstance(spec.get('region'), str) or not re.fullmatch(r'[a-z0-9][a-z0-9_-]*', spec['region']):
        raise ValueError('Dataset spec region must be a lowercase identifier')
    if type(spec.get('program')) is not int or not 1 <= spec['program'] <= 99999:
        raise ValueError('Dataset spec requires a Roman program ID from 1 to 99999')
    for key in ('objects_csv', 'quality', 'split'):
        if key in spec and (not isinstance(spec[key], str) or not spec[key].strip()):
            raise ValueError(f'Dataset spec {key} must be a nonempty string')
    if 'visit_url' in spec:
        url = urlsplit(spec['visit_url']) if isinstance(spec['visit_url'], str) else None
        if not url or url.scheme != 'https' or not url.hostname or url.username or url.password or url.query or url.fragment:
            raise ValueError('Dataset spec visit_url must be a public HTTPS URL without a query or fragment')
    for key in ('bands', 'required'):
        if key == 'required' and key not in spec:
            continue
        if not isinstance(spec.get(key), list) or not spec[key] or any(
            not isinstance(band, str) or band not in BANDS for band in spec[key]
        ):
            raise ValueError(f'Dataset spec {key} must list Roman imaging filters')
    if not set(spec.get('required', [])).issubset(spec['bands']):
        raise ValueError('Dataset spec required filters must also be requested')
    if type(spec.get('size', 1024)) is not int or type(spec.get('scale', .11)) not in (int, float):
        raise ValueError('Dataset spec size must be an integer and scale must be numeric')
    return spec
