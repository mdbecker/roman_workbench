import tempfile
import numpy as np
import unittest
from pathlib import Path
from types import SimpleNamespace

from roman_workbench.cli import export
from roman_workbench.core import read_json, write_json
from roman_workbench.experiments import make_plan, score_plan

ROOT = Path(__file__).resolve().parents[1]


class DiscoveryWorkflow(unittest.TestCase):
    def test_shape_eligibility_and_legacy(self):
        dataset = ROOT / 'demo'
        ds = read_json(dataset / 'dataset.json')
        sample, other = ds['samples'][:2]
        candidate = {'kind': 'box', 'label': 'jet', 'points': [[5, 5], [20, 20]], 'eligibility': 'candidate'}
        eligible = {**candidate, 'points': [[20, 20], [30, 30]], 'eligibility': 'eligible', 'association': 'supported'}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = {'dataset_id': ds['dataset_id'], 'annotations': {
                sample['sample_id']: {'visibility': 'uncertain', 'classification': 'unknown', 'shapes': [candidate, eligible]},
                other['sample_id']: {'visibility': 'visible', 'classification': 'jet', 'shapes': [candidate]},
            }}
            reviews = root / 'reviews.json'
            write_json(reviews, data)
            output = root / 'training'
            export(SimpleNamespace(dataset=dataset, annotations=reviews, out=output, bands=['F213'], allow_synthetic=True))
            coco = read_json(output / 'coco.json')
            self.assertEqual(len(coco['images']), 1)
            self.assertEqual([a['bbox'] for a in coco['annotations']], [[20,20,10,10]])
            self.assertIn('wcs', read_json(output / 'training_manifest.json')['rows'][0])
            # Existing geometry with no eligibility field remains compatible.
            data['annotations'][sample['sample_id']] = {'visibility':'visible','classification':'jet',
                'shapes':[{'kind':'box','label':'jet','points':[[1,1],[5,5]]}]}
            write_json(reviews, data)
            export(SimpleNamespace(dataset=dataset, annotations=reviews, out=root/'legacy', bands=['F213'], allow_synthetic=True))
            self.assertEqual(len(read_json(root/'legacy'/'coco.json')['annotations']), 1)

    def test_band_specific_eligibility_and_ignore_mask(self):
        dataset = ROOT / 'demo'
        ds = read_json(dataset / 'dataset.json')
        sample = ds['samples'][0]
        base = {'kind':'box','label':'planetary_nebula','eligibility':'eligible',
                'association':'supported'}
        optical = {**base,'points':[[10,10],[25,25]],'confirmed_bands':['F062']}
        infrared = {**base,'points':[[40,40],[50,50]],'confirmed_bands':['F213']}
        excluded = {**base,'points':[[45,45],[60,60]],'eligibility':'excluded'}
        empty = {**base,'points':[[65,65],[70,70]],'confirmed_bands':[]}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            reviews = root/'reviews.json'
            write_json(reviews, {'dataset_id':ds['dataset_id'],'annotations':{
                sample['sample_id']:{'visibility':'visible','classification':'planetary_nebula',
                                     'shapes':[optical,infrared,excluded,empty]}}})
            for bands, count in [(['F213'],1),(['F062'],1),(['F062','F213'],2),(['F158'],0)]:
                out = root/('-'.join(bands))
                export(SimpleNamespace(dataset=dataset,annotations=reviews,out=out,bands=bands,allow_synthetic=True))
                self.assertEqual(len(read_json(out/'coco.json')['annotations']),count)
                if not count: continue
                row = read_json(out/'training_manifest.json')['rows'][0]
                with np.load(out/row['file']) as npz:
                    mask = npz['ignore']
                    self.assertEqual(mask.dtype, np.dtype(bool))
                    self.assertEqual(mask.shape, (sample['height'],sample['width']))
                    self.assertTrue(mask[55,55])
                    self.assertTrue(mask[67,67])
                    self.assertEqual(bool(mask[15,15]),'F062' not in bands)
                    self.assertEqual(bool(mask[47,47]),'F213' not in bands)

    def test_frozen_experiment_and_score(self):
        plan = make_plan([ROOT/'demo'], 'test', 42, {'width':64})
        self.assertEqual(plan['cases'], make_plan([ROOT/'demo'], 'test', 42, {'width':64})['cases'])
        row = {'case_id': plan['cases'][0]['case_id'], 'status':'visible','seconds':12,
               'searched_fraction':1,'known_positive':True,'recovered':True,
               'confirmed_candidates':1,'false_candidates':1,'unknown_candidates':2}
        score = score_plan(plan, [row])
        self.assertEqual(score['case_recall'], 1)
        self.assertEqual(score['adjudicated_precision'], .5)
        self.assertEqual(score['unknown_candidates'], 2)
        self.assertEqual(score['reviewed'], 1)
        with self.assertRaises(ValueError):
            score_plan(plan, [row, row])
        with self.assertRaises(ValueError):
            score_plan(plan, [{**row,'known_positive':False}])
