from types import SimpleNamespace
import numpy as np
from roman_workbench.core import sky_grid,pixel_to_sky,sky_to_pixel,sex
from roman_workbench.archive import parse_product,circle_from_stcs,product_candidate,scan_objects
from roman_workbench.catalogs import carina,hops99
from roman_workbench.extraction import Accumulator,project
from roman_workbench.cli import DemoArchive,demo,validate,export
from roman_workbench.analysis import match_gaussian,residual
from roman_workbench.core import read_json,write_json

def test_tan():
    for ra,dec in [(359.99,-5.4),(0.01,82),(83.8,-5.4)]:
        grid=sky_grid(ra,dec,32,.11);x,y=sky_to_pixel(*grid,ra,dec,32,.11);yy,xx=np.indices((32,32));np.testing.assert_allclose(x,xx,atol=1e-6);np.testing.assert_allclose(y,yy,atol=1e-6)

def test_catalog():
    c=carina(); assert len(c)==24; assert len({x['id'] for x in c})==24;assert c[14]['group_id']==c[15]['group_id'];assert 83<hops99()['ra']<84

def test_product_and_wrap():
    p=parse_product('mast:roman/product/r00186_p_v01004007001012_10m6x2y50_f184_coadd.asdf'); assert p['visit']=='0018601004007001012';assert p['band']=='F184'
    assert parse_product('x_f184_cal.asdf') is None
    circle=circle_from_stcs('POLYGON ICRS 359.9 -0.1 0.1 -0.1 0.1 0.1 359.9 0.1');assert circle[2]<.3
    assert product_candidate({'footprint_circle':circle},{'ra':0,'dec':0},0)
    assert not product_candidate({'footprint_circle':circle},{'ra':4,'dec':0},0)

def patch(x,w,valid=None,unit='MJy/sr'):
    a=np.full((2,2),x,'f4'); weight=np.full((2,2),w,'f4'); v=np.ones((2,2),bool) if valid is None else valid;return dict(science=a,weight=weight,err=np.ones((2,2),'f4'),valid=v,unit=unit,real_weight=True,metadata={},native_bounds=[0,0,2,2])
def test_weight_and_visit_dedup():
    a=Accumulator((2,2),'weighted');p=lambda v,c:{'name':c,'visit':v,'uri':c};a.accept(p('a','cell1'),patch(2,1));a.accept(p('a','cell2'),patch(4,2));a.accept(p('b','cell3'),patch(10,2));a.accept(p('c','cell4'),patch(100,10,unit='DN/s'));r=a.finish();np.testing.assert_allclose(r['science'],7);np.testing.assert_allclose(r['weight'],4);assert (r['coverage']==2).all();assert len(r['skipped'])==1;np.testing.assert_allclose(r['uncertainty'],np.sqrt(8)/4)
def test_missing_weight():
    a=Accumulator((2,2),'weighted');p=patch(2,1);p['real_weight']=False;a.accept({'name':'x','visit':'a'},p);assert a.finish() is None

def test_partial_skycell():
    with DemoArchive().open('synthetic/0/0/F213') as t:
        a=project(t,sky_grid(83.8,-5.4,128,.8));assert a['valid'].mean()>.95

def test_psf():
    a=np.ones((40,40),'f4');b=match_gaussian(a,2,4);assert abs(b[20,20]-1)<1e-6;assert np.isnan(b[0,0]);d,r=residual(a,a,1,sigma_b=a*.1);assert np.nanmax(abs(d))==0;assert np.nanmin(r)==1

def test_demo_export(tmp_path):
    root=tmp_path/'demo';ds=demo(SimpleNamespace(out=root));assert len(ds['samples'])==3;assert all(len(s['bands'])==7 for s in ds['samples']);assert validate(root)
    sid=ds['samples'][0]['sample_id'];ann={'dataset_id':ds['dataset_id'],'annotations':{sid:{'visibility':'visible','classification':'jet','shapes':[{'kind':'box','points':[[5,5],[20,30]],'label':'jet'}]}}};f=tmp_path/'reviews.json';write_json(f,ann);out=tmp_path/'export';export(SimpleNamespace(dataset=root,annotations=f,out=out,bands=['F213'],allow_synthetic=True));assert read_json(out/'coco.json')['annotations'][0]['bbox']==[5,5,15,25]
