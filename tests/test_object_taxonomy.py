"""Versioned taxonomy and conservative class-specific background tests."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
import numpy as np

from roman_workbench.cli import export, review_coverage_masks
from roman_workbench.core import read_json, write_json
from roman_workbench.taxonomy import CLASS_BY_ID, TAXONOMY


class ObjectTaxonomyTest(unittest.TestCase):
    def test_permanent_ids(self):
        self.assertEqual(CLASS_BY_ID['jet']['numeric_id'], 2)
        self.assertEqual(CLASS_BY_ID['bow_shock']['numeric_id'], 5)
        self.assertGreater(len(TAXONOMY['classes']), 150)
        self.assertEqual(len({c['numeric_id'] for c in TAXONOMY['classes']}), len(CLASS_BY_ID))

    def test_coverage_intersection(self):
        r = dict(kind='box', points=[[1,1],[10,10]], classes=['jet'], status='adjudicated')
        safe, _ = review_coverage_masks([r], {'jet','galaxy'}, 16,16)
        self.assertFalse(safe.any())
        rg = {**r,'classes':['galaxy'],'points':[[5,5],[15,15]]}
        excl = {**r,'classes':[],'status':'excluded','points':[[6,6],[7,7]]}
        safe, excluded = review_coverage_masks([r, rg, excl], {'jet','galaxy'}, 16,16)
        self.assertTrue(safe[5,5]); self.assertFalse(safe[6,6]); self.assertTrue(excluded[6,6])
        self.assertFalse(safe[4,4]); self.assertFalse(safe[11,11])
        safe, _ = review_coverage_masks([{**r,'status':'fully_searched'},r], {'jet'}, 16,16)
        self.assertTrue(safe[5,5])
        safe, _ = review_coverage_masks([r,{**r,'status':'partially_searched'}], {'jet'}, 16,16)
        self.assertFalse(safe[5,5])

    def test_export_scoped_masks_and_category_ids(self):
        dsroot = Path(__file__).resolve().parents[1]/'demo'
        ds = read_json(dsroot/'dataset.json')
        sid = ds['samples'][0]['sample_id']
        def shape(label, points, oid):
            return dict(kind='box', label=label, points=points, eligibility='eligible',
                        association='supported', confirmed_bands=['F213'], object_id=oid)
        shapes = [shape('jet', [[5,5],[10,10]], 'j'),
                  shape('galaxy', [[15,15],[20,20]], 'g')]
        region = dict(kind='box', points=[[0,0],[30,30]], classes=['jet'], status='adjudicated')
        ann = dict(coverage_policy='class_specific_v1', shapes=shapes, review_regions=[region])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); path = root/'reviews.json'
            def run(i, classes):
                write_json(path, dict(dataset_id=ds['dataset_id'], annotations={sid:ann}))
                out = root/str(i)
                export(SimpleNamespace(dataset=dsroot,annotations=path,out=out,bands=['F213'],allow_synthetic=True,classes=classes))
                coco = read_json(out/'coco.json')
                with np.load(next(out.glob('*.npz'))) as data:
                    ignore = data['ignore'].copy()
                return {x['name']:x['id'] for x in coco['categories']}, ignore
            c, mask = run(0,['jet','galaxy'])
            self.assertTrue(mask[25,25])
            self.assertFalse(mask[8,8])
            self.assertFalse(mask[16,16])
            ann['shapes'].reverse()
            c2, mask = run(1,['jet'])
            self.assertEqual(c['jet'],c2['jet'])
            self.assertFalse(mask[25,25])
            self.assertTrue(mask[16,16])
