"""Reproducible tests with artificial cohorts and timestamps; no economic data."""
import argparse,csv,copy,math
from pathlib import Path
from direction_sandbox_v0433b333 import audit_order,cohort_diagnostic,FAMILIES,BINDINGS
T0='2020-01-01T00:00:00Z'; T1='2020-01-02T00:00:00Z'; T2='2020-01-03T00:00:00Z'; END='2020-01-11T00:00:00Z'; CUT='2020-01-12T00:00:00Z'; FUT='2020-01-13T00:00:00Z'; PRE='2019-12-31T00:00:00Z'
RESULTS=[]
def check(name,fid,expected,fn):
    try:
        got=fn(); ok=got==expected; actual=str(got)
    except (ValueError,KeyError,TypeError) as e:
        ok=expected=='REJECT' and isinstance(e,ValueError); actual='REJECT: '+str(e)
    except Exception as e: ok=False; actual=repr(e)
    RESULTS.append(dict(Test_ID=f'T333-{len(RESULTS)+1:03d}',Family_ID=fid,Test=name,Expected=str(expected),Actual=actual,Result='PASS' if ok else 'FAIL'))
def record(t,id):return dict(event_time=t,available_at=t,first_seen_at=t,source_id='synthetic',record_id=id,vintage='v1')
def order_row(fid,bid,stage,t,id):return {**record(t,id),'binding_id':bid,'stage':stage,'kind':FAMILIES[fid]['stage_codes'][stage],'entity_id':'project','episode_id':'episode'}
def run_order(fid,bid,rows,pair):return next(r['status'] for r in audit_order(fid,bid,CUT,rows)['checks'] if r['before']==pair['before'] and r['after']==pair['after'])
def mutate(x,k,v):y=copy.deepcopy(x);y[k]=v;return y
def rows_fixture(bid):
    # full: exposed 3/4 vs control 1/4; selected: exposed 1/2 vs control 1/1.
    raw=[(1,1,1),(1,1,0),(1,1,0),(1,0,1),(0,1,1),(0,0,0),(0,0,0),(0,0,0)]
    p=dict(protocol_id='synthetic_protocol',frozen_at=PRE,index_at=T0,horizon_days=10,eligible_ids=[f'u{i}' for i in range(8)],exposure_definition='synthetic exposure at baseline',outcome_definition='synthetic event by horizon',selection_definition='synthetic retrospective inclusion')
    rows=[dict(unit_id=f'u{i}',binding_id=bid,eligibility_known_at=PRE,index_at=T0,exposure=x,exposure_record=record(PRE,f'x{i}'),outcome_status='OBSERVED',outcome=y,outcome_record=record(T1 if y else END,f'y{i}'),selected=s,selection_known_at=END) for i,(x,y,s) in enumerate(raw)]
    return p,rows
def editrow(rows,i,k,v):a=copy.deepcopy(rows);a[i][k]=v;return a
for fid,fam in FAMILIES.items():
    bids=[b for b,r in BINDINGS.items() if r['Family_ID']==fid];bid=bids[0]
    for i,pair in enumerate(fam['order_checks']):
        a,b=pair['before'],pair['after']; r1=order_row(fid,bid,a,T1,'a');r2=order_row(fid,bid,b,T2,'b')
        check(f'{a} then {b}',fid,'ORDER_CONSISTENT',lambda:run_order(fid,bid,[r1,r2],pair))
        check(f'{b} then {a}',fid,'ORDER_CONFLICT' if pair['rule']=='PREREQUISITE' else 'ALTERNATIVE_ORDER',lambda:run_order(fid,bid,[{**r1,**record(T2,'a')},{**r2,**record(T1,'b')}],pair))
        check(f'{a}/{b} same time',fid,'SAME_TIME_UNRESOLVED',lambda:run_order(fid,bid,[r1,{**r2,**record(T1,'b')}],pair))
        check(f'missing {b}',fid,'MISSING_STAGE',lambda:run_order(fid,bid,[r1],pair))
    first=fam['order_checks'][0];r1=order_row(fid,bid,first['before'],T1,'a');r2=order_row(fid,bid,first['after'],T2,'b')
    for b in bids:
        check('exact context binding '+b,fid,'BLOCK_PENDING_TEST',lambda:audit_order(fid,b,CUT,[{**r1,'binding_id':b},{**r2,'binding_id':b}])['production_policy'])
    check('future first seen',fid,'REJECT',lambda:audit_order(fid,bid,CUT,[mutate(r1,'first_seen_at',FUT),r2]))
    check('duplicate stage different record',fid,'REJECT',lambda:audit_order(fid,bid,CUT,[r1,mutate(r1,'record_id','x')]))
    check('wrong knowledge/occurrence kind',fid,'REJECT',lambda:audit_order(fid,bid,CUT,[mutate(r1,'kind','WORLD' if r1['kind']=='BELIEF' else 'BELIEF')]))
    check('different entity does not satisfy stage',fid,'MISSING_STAGE',lambda:run_order(fid,bid,[r1,mutate(r2,'entity_id','project2')],first))
    check('wrong context',fid,'REJECT',lambda:audit_order(fid,bid,CUT,[mutate(r1,'binding_id','unbound')]))
    p,rows=rows_fixture(bid)
    def cohort(pp=p,rr=rows,cut=CUT):return cohort_diagnostic(fid,bid,pp,rr,cut)
    check('full cohort rates difference',fid,0.5,lambda:cohort()['full']['complete_case_difference'])
    check('selected cohort reverses sign',fid,-0.5,lambda:cohort()['selected']['complete_case_difference'])
    check('selection distortion',fid,-1.0,lambda:cohort()['selected_minus_full'])
    check('post-baseline selection flagged',fid,True,lambda:cohort()['post_baseline_selection_present'])
    check('no causal conclusion',fid,'NOT_ESTABLISHED',lambda:cohort()['causal_identification'])
    cens=copy.deepcopy(rows);cens[0].update(outcome=None,outcome_status='CENSORED');cens[4].update(outcome=None,outcome_status='COMPETING_UNRESOLVED')
    check('unknowns yield worst-case bounds',fid,[0.25,0.75],lambda:cohort(rr=cens)['full']['missing_outcome_bounds'])
    check('unknown not treated as zero',fid,1,lambda:cohort(rr=cens)['full']['groups']['1']['unknown'])
    check('missing eligible unit',fid,'REJECT',lambda:cohort(rr=rows[:-1]))
    check('duplicate unit',fid,'REJECT',lambda:cohort(rr=rows+[rows[0]]))
    check('future eligible roster',fid,'REJECT',lambda:cohort(rr=editrow(rows,0,'eligibility_known_at',T1)))
    check('future exposure',fid,'REJECT',lambda:cohort(rr=editrow(rows,0,'exposure_record',record(T1,'x0'))))
    check('post-baseline frozen protocol',fid,'REJECT',lambda:cohort(pp=mutate(p,'frozen_at',T1)))
    check('early non-event',fid,'REJECT',lambda:cohort(rr=editrow(rows,3,'outcome_record',record(T1,'y3'))))
    check('unmatured cohort',fid,'REJECT',lambda:cohort(cut=T2))
    check('censored non-null rejected',fid,'REJECT',lambda:cohort(rr=editrow(rows,0,'outcome_status','CENSORED')))
    check('bad context cohort',fid,'REJECT',lambda:cohort(rr=editrow(rows,0,'binding_id','invalid')))
    check('exposure not binary',fid,'REJECT',lambda:cohort(rr=editrow(rows,0,'exposure',True)))
    check('unknown outcome with no known outcomes',fid,None,lambda:cohort(rr=[{**r,'outcome_status':'UNKNOWN','outcome':None} for r in rows])['full']['complete_case_difference'])
    check('no overlap in exposure groups gives undefined difference',fid,None,lambda:cohort(rr=[{**r,'exposure':1} for r in rows])['full']['complete_case_difference'])
# Targeted malformed metadata and selection timing checks.
fid=next(iter(FAMILIES));bid=next(b for b,r in BINDINGS.items() if r['Family_ID']==fid);p,rows=rows_fixture(bid)
def co(pp=p,rr=rows):return cohort_diagnostic(fid,bid,pp,rr,CUT)
check('naive timezone rejected',fid,'REJECT',lambda:co(pp=mutate(p,'index_at','2020-01-01T00:00:00')))
check('invalid horizon',fid,'REJECT',lambda:co(pp=mutate(p,'horizon_days',0)))
check('duplicate roster identity',fid,'REJECT',lambda:co(pp=mutate(p,'eligible_ids',p['eligible_ids']+[p['eligible_ids'][0]])))
check('selection in future',fid,'REJECT',lambda:co(rr=editrow(rows,0,'selection_known_at',FUT)))
check('pre-baseline selection not marked future',fid,False,lambda:co(rr=[{**r,'selection_known_at':PRE} for r in rows])['post_baseline_selection_present'])
check('reused source record',fid,'REJECT',lambda:co(rr=editrow(rows,1,'exposure_record',rows[0]['exposure_record'])))
check('cutoff-time boundary valid',fid,0.5,lambda:co(rr=editrow(rows,0,'outcome_record',{**record(T1,'y0'),'first_seen_at':CUT}))['full']['complete_case_difference'])
check('equal baseline exposure allowed',fid,0.5,lambda:co(rr=editrow(rows,0,'exposure_record',record(T0,'x0')))['full']['complete_case_difference'])
check('misaligned index',fid,'REJECT',lambda:co(rr=editrow(rows,0,'index_at',T1)))
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--csv',action='store_true');args=parser.parse_args()
    if args.csv:
        with Path(__file__).with_name('synthetic_tests_v0433b333.csv').open('w',newline='',encoding='utf-8-sig') as f:
            w=csv.DictWriter(f,fieldnames=list(RESULTS[0]));w.writeheader();w.writerows(RESULTS)
    fails=[r for r in RESULTS if r['Result']!='PASS']
    print(f'{len(RESULTS)-len(fails)}/{len(RESULTS)} PASS')
    for r in fails: print(r)
    raise SystemExit(bool(fails))
