import unittest
from roman_workbench.exclusion import aliases, footprint, intersects, contains, screen

def sample(ra,dec,width=100,height=100,scale=1,rot=0):
    import math
    a=math.radians(rot);s=scale/3600
    return {'ra':ra,'dec':dec,'width':width,'height':height,'wcs':{'fits_header':{'CTYPE1':'RA---TAN','CTYPE2':'DEC--TAN','CRVAL1':ra,'CRVAL2':dec,'CRPIX1':(width+1)/2,'CRPIX2':(height+1)/2,'CD1_1':-s*math.cos(a),'CD1_2':s*math.sin(a),'CD2_1':-s*math.sin(a),'CD2_2':-s*math.cos(a),'RADESYS':'ICRS','CUNIT1':'deg','CUNIT2':'deg'}}}

class FootprintTests(unittest.TestCase):
    def test_exact_edge_overlap_and_cap_only(self):
        a=footprint(sample(83,0));b=footprint(sample(83+80/3600,0));c=footprint(sample(83+110/3600,0))
        self.assertTrue(intersects(a,b));self.assertFalse(intersects(a,c))
        self.assertTrue(contains(a,[83,0]));self.assertFalse(contains(a,[83+60/3600,0]))
    def test_wrap_and_pole(self):
        self.assertTrue(intersects(footprint(sample(359.99,0)),footprint(sample(.01,0))))
        self.assertTrue(intersects(footprint(sample(0,89.999)),footprint(sample(180,89.999))))
    def test_rotated_rectangles(self):
        a=footprint(sample(10,10,width=200,height=10,rot=45))
        self.assertTrue(intersects(a,footprint(sample(10,10,width=200,height=10,rot=-45))))
    def test_alias_namespace_and_shorthand(self):
        keys=aliases({'id':'orion:SMZ=111','catalog_metadata':{'SMZ':'111','n_SMZ':'N','HH':'541/882','SMZ2':''}})
        self.assertIn('dfs:111',keys);self.assertNotIn('smz:111',keys);self.assertIn('hh:882',keys)
        keys=aliases({'id':'mho:22','catalog_metadata':{'MHO':'22','ONames':'YBD21/24,1-22/SMZ11/13'}})
        self.assertIn('smz:11',keys);self.assertIn('smz:13',keys);self.assertNotIn('smz:22',keys)
    def test_offset_candidate_identity_and_extent(self):
        fp=footprint(sample(83,0));idx={'blocked_aliases':{'smz:42':'assoc'},'footprints':[{'footprint_id':'f','footprint':fp}],'context_exposures':[],'blocked_catalog_records':[]}
        remote=footprint(sample(84,0));candidate={'ra':83,'dec':0,'catalog_metadata':{'SMZ':'42','n_SMZ':'K'}}
        self.assertEqual(screen(idx,candidate,remote)['status'],'blocked_or_manual_hold')
        self.assertIn('candidate_reference_in_exposed_parent',{x['reason'] for x in screen(idx,candidate,remote)['reasons']})
        candidate={'ra':83+80/3600,'dec':0,'extent_arcsec':100}
        self.assertIn('possible_candidate_extent_overlap',{x['reason'] for x in screen(idx,candidate,remote)['reasons']})
        self.assertEqual(screen(idx,{'ra':84,'dec':0},remote)['status'],'no_known_blocker_requires_adjudication')
    def test_non_tan_fails_closed(self):
        a=sample(83,0);a['wcs']['fits_header']['CTYPE1']='RA---CAR';a['wcs']['fits_header']['CTYPE2']='DEC--CAR'
        with self.assertRaises(ValueError):footprint(a)
