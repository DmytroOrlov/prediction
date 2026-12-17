"""Bounded review-gate and synthetic handoff smoke tests. No real metric bindings."""
import argparse,csv,json,math
from pathlib import Path
from audit_gate_v0433b4 import route,load_routes
from calculator_v0433b31 import calculate
from common_factor_sandbox_v0433b332 import joint_scenarios
from forecast_sandbox_v0433b322 import scenarios
ROOT=Path(__file__).resolve().parent
R=load_routes(); tests=[]
def check(name,fn,expect=True):
    try:
        val=fn();ok=bool(val)==expect;detail=str(val)
    except ValueError as e:
        ok=expect=='REJECT';detail='REJECT: '+str(e)
    except Exception as e:
        ok=False;detail=repr(e)
    tests.append(dict(Test=name,Expected='REJECT' if expect=='REJECT' else str(expect),Actual=detail,Result='PASS' if ok else 'FAIL'))
# Route gate is read-only and conservative; it does not call downstream engines.
check('Every registered edge stays blocked',lambda:all(not route(k,routes=R)['production_allowed'] for k in R))
for m in ('CALCULATOR','CAUSAL','FORECAST','METRIC','COMMON_FACTOR','DIRECTION'):
    k=next(k for k,r in R.items() if r['Review_route']==m)
    check(m+' review route',lambda k=k,m=m:route(k,purpose='SYNTHETIC_DESIGN',routes=R)['Review_route']==m and route(k,routes=R)['graph_writes']==0)
check('F136 has one primary forecast route',lambda:sum(r['Family_ID'].endswith('136') and r['Review_route']=='FORECAST' for r in R.values())==10 and all(r['Review_route']=='FORECAST' for r in R.values() if r['Family_ID'].endswith('136')))
k=next(k for k,r in R.items() if r['Review_route'].startswith('DEFER'))
check('Deferred route is review only',lambda:route(k,purpose='SYNTHETIC_DESIGN',routes=R)['permission']=='REVIEW_ONLY')
check('Production request rejected',lambda:route(k,purpose='PRODUCTION',routes=R),'REJECT')
check('Unknown edge rejected',lambda:route('UNKNOWN',routes=R),'REJECT')
# Explicit synthetic adapter: joint event atoms + isolated arithmetic -> forecast mixture.
# This is a math handoff example, NOT a binding between real family contexts.
rule=next(r for r in json.loads((ROOT/'rule_catalog_v0433b31.json').read_text(encoding='utf-8')) if r['rule_id']=='R31-140')
issue='2020-01-03T00:00:00Z'; feature={'lineage_id':'synthetic-assumption','source_id':'DEMO','vintage_id':'v1','vintage_at':'2020-01-01T00:00:00Z','available_at':'2020-01-01T00:00:00Z','first_seen_at':'2020-01-01T00:00:00Z','valid_at':'2020-01-01T00:00:00Z','kind':'PLAN','derived_from_future_label':False,'circular_target_derivation':False}
atoms=[{'scenario_id':'both','weight':.4,'A':True,'B':True},{'scenario_id':'a','weight':.1,'A':True,'B':False},{'scenario_id':'b','weight':.1,'A':False,'B':True},{'scenario_id':'neither','weight':.4,'A':False,'B':False}]
def mix(atomrows,*,future=False,wrong_context=False):
    j=joint_scenarios(atomrows);rows=[]
    for a in atomrows:
        v=calculate(rule,{'loan_balance':100,'property_value':200 if a['A'] else 400},sandbox_only=True,scope_confirmed=True)
        f=dict(feature);f['first_seen_at']='2020-01-04T00:00:00Z' if future else f['first_seen_at']
        rows.append(dict(scenario_id=a['scenario_id'],weight=a['weight'],event=int(a['A'] and a['B']),conditional_mean=v,context_id='OTHER' if wrong_context else 'DEMO',unit='ratio',features=[f]))
    return j,scenarios(rows,issue,context_id='DEMO',unit='ratio',partition_reviewed=True)
check('Joint factor atoms -> forecast preserves joint probability, not independence',lambda:(lambda j,f:math.isclose(j['p_joint'],f['event_probability']) and math.isclose(f['event_probability'],.4) and math.isclose(j['independence_comparator'],.25))(*mix(atoms)))
check('Calculator -> forecast weighted value, no production permission',lambda:(lambda j,f:math.isclose(f['expected_value'],.375) and f['production_policy']=='BLOCK_PENDING_TEST' and j['graph_writes']==0)(*mix(atoms)))
check('Future feature blocks combined scenario',lambda:mix(atoms,future=True),'REJECT')
check('Cross-context mismatch blocks combined scenario',lambda:mix(atoms,wrong_context=True),'REJECT')
check('Duplicate scenario atom blocks combined scenario',lambda:mix(atoms+[atoms[0]]),'REJECT')
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--csv');a=parser.parse_args()
    if a.csv:
        with open(a.csv,'w',encoding='utf-8-sig',newline='') as f:w=csv.DictWriter(f,fieldnames=list(tests[0]));w.writeheader();w.writerows(tests)
    print(f'{sum(t["Result"]=="PASS" for t in tests)}/{len(tests)} PASS')
    for t in tests:
        if t['Result']!='PASS':print(t)
    raise SystemExit(any(t['Result']!='PASS' for t in tests))
