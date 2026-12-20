import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from roman_workbench.cli import main


class ReleaseSpecTest(unittest.TestCase):
    def test_two_programs_can_share_a_region_label(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            targets = root / 'targets.csv'
            targets.write_text('id,ra_deg,dec_deg\nfield,80,-69\n')
            visits = root / 'visits.csv'
            products = root / 'products.csv'
            programs = (1006, 1083)
            official_suffix = '01001001001001'
            with visits.open('w', newline='') as file:
                writer = csv.writer(file)
                writer.writerow(['visit_id', 'exposure_type'])
                for program in programs:
                    writer.writerow([f'{program:05d}{official_suffix}', 'WFI_IMAGE'])
            with products.open('w', newline='') as file:
                writer = csv.writer(file)
                writer.writerow(['uri'])
                for program in programs:
                    for suffix in (official_suffix, '01001001001002'):
                        writer.writerow([f'r{program:05d}_p_v{suffix}_082m68x61y28_f213_coadd.asdf'])

            for program in programs:
                with self.subTest(program=program):
                    spec = {
                        'schema_version': 1, 'region': 'shared-field', 'program': program,
                        'objects_csv': targets.name, 'bands': ['F213'], 'size': 128,
                        'scale': 0.2, 'split': 'development',
                    }
                    spec_path = root / f'{program}.json'
                    spec_path.write_text(json.dumps(spec))
                    out = root / f'plan-{program}'
                    status = main([
                        'scan', '--dataset-spec', str(spec_path), '--cache', str(root / 'cache'),
                        '--visits', str(visits), '--product-list', str(products), '--out', str(out),
                    ])
                    self.assertEqual(status, 0)
                    plan = json.loads((out / 'scan.json').read_text())
                    self.assertEqual(plan['dataset_spec'], spec)
                    self.assertEqual(plan['required'], ['F213'])
                    self.assertEqual((plan['size'], plan['scale']), (128, 0.2))
                    self.assertEqual([p['visit'] for p in plan['products']], [f'{program:05d}{official_suffix}'])
                    self.assertEqual(plan['objects'][0]['id'], 'field')
                    self.assertEqual(plan['objects'][0]['split'], 'development')
                    self.assertEqual(plan['objects'][0]['status'], 'candidate')
