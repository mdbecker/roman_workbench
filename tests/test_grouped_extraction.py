from types import SimpleNamespace
from roman_workbench import cli

def test_grouped_extraction_preserves_acceptance_priority(tmp_path, monkeypatch):
    objects=[dict(id=str(i), status='candidate',candidate_products=[str(i%2)]) for i in range(10)]
    plan=dict(region='orion',size=32,scale=.11,requested=['F213'],required=['F213'],seed=42,products=[],objects=objects)
    rejected={'1','3','7'}
    batches={}
    def fake_batch(root,archive,group,products,args):
        batches.setdefault(root.name,[]).append([o['id'] for o in group])
        return ([{'id':o['id']} for o in group if o['id'] not in rejected],
                [{'id':o['id'],'status':'required bands missing'} for o in group if o['id'] in rejected])
    monkeypatch.setattr(cli,'extract_batch',fake_batch)
    def run(name,grouped):
        return cli.extract(SimpleNamespace(out=tmp_path/name,n=6,batch=2,mode='weighted',resume=False,group_products=grouped),plan,None)
    base=run('base',False); optimized=run('optimized',True)
    assert [s['id'] for s in base['samples']]==[s['id'] for s in optimized['samples']]==['0','2','4','5','6','8']
    assert sorted(a['id'] for a in base['attempts'])==sorted(a['id'] for a in optimized['attempts'])
    assert batches['base'] != batches['optimized']
    assert sorted(i for b in batches['optimized'] for i in b)==list('012345678')

def test_grouped_resume_preserves_preexisting_samples(tmp_path, monkeypatch):
    objects=[dict(id=str(i),status='candidate',candidate_products=[str(i%2)]) for i in range(8)]
    plan=dict(region='orion',size=32,scale=.11,requested=['F213'],required=['F213'],seed=42,products=[],objects=objects)
    monkeypatch.setattr(cli,'extract_batch',lambda root,archive,group,products,args: ([{'id':o['id']} for o in group],[]))
    a=SimpleNamespace(out=tmp_path/'resume',n=2,batch=2,mode='weighted',resume=False,group_products=True)
    cli.extract(a,plan,None)
    a.resume=True;a.n=6
    ds=cli.extract(a,plan,None)
    assert [s['id'] for s in ds['samples']]==list('012345')
