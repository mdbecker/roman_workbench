"""Small offline experiment ledger; no archive access or model training."""
import hashlib
import math
import random
from pathlib import Path
from .core import read_json, write_json, now


def make_plan(datasets, name, seed, settings):
    rows, sources, seen, groups = [], [], set(), {}
    for root in datasets:
        raw = (Path(root) / 'dataset.json').read_bytes()
        manifest = read_json(Path(root) / 'dataset.json')
        did = manifest['dataset_id']
        if did in seen:
            raise ValueError('Duplicate dataset in experiment')
        seen.add(did)
        sources.append({'dataset_id': did, 'manifest_sha256': hashlib.sha256(raw).hexdigest(),
                        'accepted': len(manifest['samples']), 'attempt_records': len(manifest.get('attempts', []))})
        for sample in manifest['samples']:
            group, split = sample['group_id'], sample['split']
            if groups.setdefault(group, split) != split:
                raise ValueError('Physical group appears in multiple splits')
            rows.append({'dataset_id': did, 'sample_id': sample['sample_id'],
                         'group_id': group, 'split': split,
                         'area_arcsec2': sample['width'] * sample['height'] * sample['scale_arcsec']**2})
    random.Random(seed).shuffle(rows)
    for i, row in enumerate(rows, 1):
        row['case_id'] = f'case-{i:04d}'
    return {'schema_version': 1, 'name': name, 'seed': seed, 'created_utc': now(),
            'settings': settings, 'sources': sources, 'cases': rows,
            'note': 'Keep the case mapping private for blind review. Repeated physical groups are not independent.'}


def score_plan(plan, observations):
    cases = {row['case_id']: row for row in plan['cases']}
    seen, statuses = set(), {}
    seconds = area = 0.0
    known = recovered = adjudicated = confirmed = false = unknown = 0
    groups = set()
    for row in observations:
        case = row.get('case_id')
        if case not in cases or case in seen:
            raise ValueError('Unknown or duplicate experiment case')
        seen.add(case)
        status = row.get('status')
        if status not in ('visible', 'partial', 'uncertain', 'not_visible', 'unusable'):
            raise ValueError('Invalid observation status')
        elapsed = row.get('seconds')
        if type(elapsed) not in (int, float) or not math.isfinite(elapsed) or elapsed < 0:
            raise ValueError('Each observation needs nonnegative elapsed seconds')
        counts = [row.get(key, 0) for key in ('confirmed_candidates', 'false_candidates', 'unknown_candidates')]
        if any(type(n) is not int or n < 0 for n in counts):
            raise ValueError('Candidate counts must be nonnegative integers')
        truth = row.get('known_positive', False)
        hit = row.get('recovered', False)
        if type(truth) is not bool or type(hit) is not bool or hit and not truth:
            raise ValueError('Recovery requires independently established positive truth')
        fraction = row.get('searched_fraction')
        if type(fraction) not in (int, float) or not math.isfinite(fraction) or not 0 <= fraction <= 1:
            raise ValueError('Each observation needs searched_fraction between 0 and 1')
        statuses[status] = statuses.get(status, 0) + 1
        seconds += elapsed
        area += cases[case]['area_arcsec2'] * fraction / 3600**2
        groups.add(cases[case]['group_id'])
        known += truth
        recovered += hit
        confirmed += counts[0]
        false += counts[1]
        unknown += counts[2]
        adjudicated += counts[0] + counts[1]
    return {'planned': len(cases), 'reviewed': len(seen), 'distinct_reviewed_groups': len(groups),
            'statuses': statuses, 'mean_seconds': seconds / len(seen) if seen else None,
            'known_positive_cases': known, 'recovered_positive_cases': recovered,
            'case_recall': recovered / known if known else None,
            'confirmed_candidates': confirmed, 'false_candidates': false, 'unknown_candidates': unknown,
            'adjudicated_precision': confirmed / adjudicated if adjudicated else None,
            'searched_case_area_deg2': area, 'false_candidates_per_case_deg2': false / area if area else None,
            'note': 'Case-level metrics; repeated or overlapping cutouts are not independent sky area. Unknowns excluded from adjudicated precision; no truth inferred from catalog membership.'}
