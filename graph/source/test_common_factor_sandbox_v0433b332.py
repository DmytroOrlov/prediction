"""Reproducible synthetic tests; no historical data or calibration."""
from common_factor_sandbox_v0433b332 import audit_episode, joint_scenarios, CATALOG
from copy import deepcopy
from pathlib import Path
from math import isclose
import csv,json,sys
C=json.loads(CATALOG.read_text(encoding='utf-8')); T='2020-01-03T00:00:00Z'; L='2020-01-02T18:00:00Z'; FUT='2020-01-04T00:00:00Z'
def fixture(b,kind=None):
    root=dict(mode='SYNTHETIC',root_id='ROOT-1',anchor_namespace='DEMO',anchor_id='EP-1',kind=kind or b['Allowed_root_kinds'].split('|')[0],origin_scope=b['From_scope'],factor_label='illustrative root',onset='2020-01-01T10:00:00Z',available_at='2020-01-01T11:00:00Z',registered_at='2020-01-01T12:00:00Z')
    rs=[]; ls=[]
    for i,side in enumerate(('A','B')):
        r=dict(mode='SYNTHETIC',source_id='SOURCE-'+str(i),record_id='R'+str(i),vintage='V1',origin_namespace='DEMO',origin_id='O'+str(i),role='FORECAST' if root['kind']=='SHARED_INFORMATION' else 'OBSERVATION',scope=b['From_scope' if side=='A' else 'To_scope'],metric=b['From_metric' if side=='A' else 'To_metric'],unit='SYNTHETIC_UNIT',period='DEMO_PERIOD',value=float(i+1),observed_at='2020-01-02T10:00:00Z',published_at='2020-01-02T11:00:00Z',available_at='2020-01-02T12:00:00Z',first_seen_at='2020-01-02T13:00:00Z')
        a={k:r[k] for k in ('source_id','record_id','vintage')};a.update(root_id=root['root_id'],binding_id=b['Binding_ID'],side=side,mapping_status='EXPLICIT_SYNTHETIC',mapping_reason='declared illustrative mapping',linked_at=L)
        rs.append(r);ls.append(a)
    return [[root],rs,ls]
def call(f):return audit_episode(T,*f,catalog=C)
results=[]
def test(name,subject,expected,fn,predicate=None):
    try:
        x=fn(); ok=expected=='ACCEPT' and (predicate(x) if predicate else True); detail=json.dumps(x,ensure_ascii=False,sort_keys=True) if ok else 'Unexpected acceptance or value'
    except (ValueError,KeyError,TypeError) as e:
        ok=expected=='REJECT'; detail=type(e).__name__+': '+str(e)
    except Exception as e:
        ok=False;detail=type(e).__name__+': '+str(e)
    results.append(dict(Test_ID=f'T332-{len(results)+1:04d}',Subject=subject,Test=name,Expected=expected,Result='PASS' if ok else 'FAIL',Detail=detail))
def mutate(f,idx,row,key,val):
    g=deepcopy(f);g[idx][row][key]=val;return g
def dup(f):return [f[0]+f[0],f[1]+f[1],f[2]+f[2]]
for b in C['bindings']:
    f=fixture(b); bid=b['Binding_ID'];kind=f[0][0]['kind']; root_count='shared_information_roots' if kind=='SHARED_INFORMATION' else 'world_candidate_roots'
    test('two endpoints, one declared root',bid,'ACCEPT',lambda:call(f),lambda x:x[root_count]==1 and x['distinct_report_records']==2 and x['explicit_attachments']==2 and x['independent_shock_count'] is None and x['graph_writes']==0)
    test('idempotent replay',bid,'ACCEPT',lambda:call(dup(f)),lambda x:x['distinct_report_records']==2 and x[root_count]==1 and x['explicit_attachments']==2)
    test('future report first seen',bid,'REJECT',lambda:call(mutate(f,1,0,'first_seen_at',FUT)))
    test('future mapping',bid,'REJECT',lambda:call(mutate(f,2,0,'linked_at',FUT)))
    test('wrong endpoint scope',bid,'REJECT',lambda:call(mutate(f,1,0,'scope','WRONG_SCOPE')))
    test('wrong endpoint metric',bid,'REJECT',lambda:call(mutate(f,1,0,'metric','WRONG_METRIC')))
    test('unknown factor',bid,'REJECT',lambda:call(mutate(f,2,0,'root_id','UNKNOWN')))
    test('unreviewed mapping',bid,'REJECT',lambda:call(mutate(f,2,0,'mapping_status','INFERRED')))
    test('conflicting source record',bid,'REJECT',lambda:call([f[0],f[1]+[dict(f[1][0],value=123)],f[2]]))
    test('same anchor assigned a second ID',bid,'REJECT',lambda:call([f[0]+[dict(f[0][0],root_id='ROOT-2')],f[1],f[2]]))
# Test same declared shock/forecast inputs used across family/scope boundaries without re-counting.
b1=next(b for b in C['bindings'] if b['Family_ID'].endswith('063'));b2=next(b for b in C['bindings'] if b['Family_ID'].endswith('138')); f1=fixture(b1,'WORLD_CANDIDATE'); f2=fixture(b2,'WORLD_CANDIDATE')
for r,a in zip(f2[1],f2[2]):r['source_id']+='-OTHER';r['origin_id']+='-OTHER';a['source_id']=r['source_id']
shared=[f1[0],f1[1]+f2[1],f1[2]+f2[2]]
test('cross-family shared anchor','F063/F138','ACCEPT',lambda:call(shared),lambda x:x['world_candidate_roots']==1 and len(x['families_linked'])==2 and x['explicit_attachments']==4)
second=deepcopy(shared);second[0].append(dict(second[0][0],root_id='ROOT-2',anchor_id='EP-2'));second[2][-1]['root_id']='ROOT-2'
test('different canonical anchors remain distinct','F063/F138','ACCEPT',lambda:call(second),lambda x:x['world_candidate_roots']==2 and x['independent_shock_count'] is None)
reprint=deepcopy(f1); rr=dict(reprint[1][0],source_id='REPRINT',record_id='COPY');reprint[1].append(rr);reprint[2].append(dict(reprint[2][0],source_id='REPRINT',record_id='COPY'))
test('reprint retains declared origin group','GLOBAL','ACCEPT',lambda:call(reprint),lambda x:x['declared_origin_groups']==2 and x['distinct_report_records']==3 and x['world_candidate_roots']==1)
forecast=deepcopy(f1);forecast[1][0]['role']='FORECAST';forecast[2][0]['side']='FACTOR';forecast[1][0]['scope']=forecast[0][0]['origin_scope']
test('forecast cannot be observation of physical factor','GLOBAL','REJECT',lambda:call(forecast))
test('live input prohibited','GLOBAL','REJECT',lambda:call(mutate(f1,0,0,'mode','LIVE')))
test('unregistered future root','GLOBAL','REJECT',lambda:call(mutate(f1,0,0,'registered_at',FUT)))
test('naive timestamp prohibited','GLOBAL','REJECT',lambda:call(mutate(f1,1,0,'available_at','2020-01-02T12:00:00')))
test('NaN observation prohibited','GLOBAL','REJECT',lambda:call(mutate(f1,1,0,'value',float('nan'))))
test('mapping before first seen','GLOBAL','REJECT',lambda:call(mutate(f1,2,0,'linked_at','2020-01-02T12:00:00Z')))
test('empty ledger no implied world shock','GLOBAL','ACCEPT',lambda:call([[],[],[]]),lambda x:x['world_candidate_roots']==0 and x['shared_information_roots']==0 and x['effect'] is None)
b=next(b for b in C['bindings'] if b['Allowed_root_kinds']=='SHARED_INFORMATION');f=fixture(b,'WORLD_CANDIDATE')
test('world root incompatible with shared forecast-only family','GLOBAL','REJECT',lambda:call(f))
# Explicit joint distribution, not multiplication of marginals.
rows=[dict(scenario_id='both',weight=.5,A=True,B=True),dict(scenario_id='neither',weight=.5,A=False,B=False)]
test('positive dependence','JOINT','ACCEPT',lambda:joint_scenarios(rows),lambda x:isclose(x['p_joint'],.5) and isclose(x['independence_comparator'],.25) and isclose(x['p_either'],.5))
rows2=[dict(scenario_id='A',weight=.5,A=True,B=False),dict(scenario_id='B',weight=.5,A=False,B=True)]
test('negative dependence','JOINT','ACCEPT',lambda:joint_scenarios(rows2),lambda x:isclose(x['p_joint'],0) and isclose(x['p_either'],1))
rows3=[dict(scenario_id=str(i),weight=.25,A=a,B=b) for i,(a,b) in enumerate([(True,True),(True,False),(False,True),(False,False)])]
test('independent example','JOINT','ACCEPT',lambda:joint_scenarios(rows3),lambda x:isclose(x['p_joint'],x['independence_comparator']) and isclose(x['p_either'],.75))
test('bad mass','JOINT','REJECT',lambda:joint_scenarios(rows[:1]))
test('duplicate atoms','JOINT','REJECT',lambda:joint_scenarios([dict(rows[0],weight=.5)]*2))
test('negative weight','JOINT','REJECT',lambda:joint_scenarios([dict(rows[0],weight=-.5),dict(rows[1],weight=1.5)]))
test('nonboolean outcome','JOINT','REJECT',lambda:joint_scenarios([dict(rows[0],A=1),rows[1]]))
test('nonfinite weight','JOINT','REJECT',lambda:joint_scenarios([dict(rows[0],weight=float('nan')),rows[1]]))
test('no scenarios','JOINT','REJECT',lambda:joint_scenarios([]))
if '--csv' in sys.argv:
    with CATALOG.with_name('synthetic_tests_v0433b332.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(results[0]));w.writeheader();w.writerows(results)
failed=[r for r in results if r['Result']!='PASS'];print(f'{len(results)-len(failed)}/{len(results)} PASS');print(*failed,sep='\n');sys.exit(bool(failed))
