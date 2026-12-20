import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from astropy.table import Table
from roman_workbench.catalogs import get_catalog, require_full_uwish2_count
from roman_workbench.config import CATALOGS
from roman_workbench.core import write_json

class UWISH2CatalogTest(unittest.TestCase):
    def test_published_excerpt_is_not_full_catalog(self):
        self.assertEqual(CATALOGS['uwish2']['table'],'J/MNRAS/454/2586/tabled1')
        with self.assertRaisesRegex(RuntimeError,'69 unique features'):
            require_full_uwish2_count(69)
        require_full_uwish2_count(33200)

    def test_reject_incomplete_download_before_cache_write(self):
        table=Table({'UWISH2':[f'feature-{i}' for i in range(69)]})
        with tempfile.TemporaryDirectory() as d, patch('astroquery.vizier.Vizier') as vizier:
            vizier.return_value.get_catalogs.return_value=[table]
            with self.assertRaisesRegex(RuntimeError,'69 unique features'):
                get_catalog('uwish2','plane',Path(d))
            self.assertEqual(vizier.return_value.get_catalogs.call_count,2)
            vizier.return_value.get_catalogs.assert_called_with('J/MNRAS/454/2586/tabled1')
            self.assertFalse((Path(d)/'catalog_uwish2.json').exists())

    def test_reject_old_cache_with_wrong_table_or_missing_features(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'catalog_uwish2.json'
            write_json(f,[{'id':'old','catalog_metadata':{'row':{'UWISH2':'feature-1'}}}])
            with self.assertRaisesRegex(RuntimeError,'1 unique features'):
                get_catalog('uwish2','plane',Path(d))
