import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from astropy.table import Table
from roman_workbench.catalogs import get_catalog, mirror_servers

class CatalogMirrorsTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.config=self.root/'mirrors.json'
        self.config.write_text(json.dumps({
            'schema_version':1,
            'preferred_endpoints':['https://second.example','https://first.example'],
            'mirrors':[
                {'base_url':'https://first.example','eligible':True,'rank':2},
                {'base_url':'https://second.example','eligible':True,'rank':1},
                {'base_url':'http://bad.example','eligible':False,'rank':None},
            ]}))
        self.table=Table({'_RAJ2000':[12.0],'_DEJ2000':[-5.0],'MHO':['42']})

    def test_config_order_and_default(self):
        self.assertEqual(mirror_servers(self.config),['second.example','first.example'])
        self.assertEqual(mirror_servers(),['vizier.idia.ac.za','vizier.cfa.harvard.edu'])

    def test_fallback_and_cache(self):
        with patch('astroquery.vizier.Vizier') as make:
            make.return_value.get_catalogs.side_effect=[OSError('network'),[self.table]]
            out=get_catalog('mho','orion',self.root,mirror_config=self.config)
            self.assertEqual(len(out),1)
            self.assertEqual([c.kwargs['vizier_server'] for c in make.call_args_list],['second.example','first.example'])
            self.assertEqual(get_catalog('mho','center',self.root,mirror_config=self.config)[0]['region'],'center')
            self.assertEqual(make.call_count,2)

    def test_invalid_response_then_success(self):
        with patch('astroquery.vizier.Vizier') as make:
            make.return_value.get_catalogs.side_effect=[[],[self.table]]
            self.assertEqual(len(get_catalog('mho','orion',self.root,mirror_config=self.config)),1)
            self.assertEqual(make.call_count,2)

    def test_all_fail_preserve_cache(self):
        cache=self.root/'catalog_mho.json'
        cache.write_text('[]')
        with patch('astroquery.vizier.Vizier') as make:
            make.return_value.get_catalogs.side_effect=OSError('network')
            with self.assertRaisesRegex(RuntimeError,'configured mirrors'):
                get_catalog('mho','orion',self.root,refresh=True,mirror_config=self.config)
        self.assertEqual(cache.read_text(),'[]')

    def test_unqualified_config_fails(self):
        data=json.loads(self.config.read_text())
        data['preferred_endpoints']=['http://bad.example']
        self.config.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError,'qualified HTTPS'):
            mirror_servers(self.config)

if __name__=='__main__':
    unittest.main()
