"""Reproduce the 185 artificial checks. No external data or graph changes."""
import copy, json
from datetime import datetime, timedelta, timezone
from causal_sandbox_v0433b321 import estimate, StudyError, GATES, load_catalog
cat=load_catalog()
T=datetime(2020,1,1,tzinfo=timezone.utc); iso=lambda d:d.isoformat()
def fixture(fid,xd='UP',yd='DOWN'):
    f=cat[fid];h=f['horizon_minutes'][0];t=T+timedelta(days=10);sc=f['scope_pairs'][0];reg=f['regimes'][0];s=dict(sandbox_only=True,family_id=fid,scope_pair=sc,regime=reg,horizon_minutes=h,x_direction=xd,y_direction=yd,x_threshold=1,y_threshold=1,min_per_arm_per_stratum=2,protocol_id='SYNTH-'+fid+'-'+xd+'-'+yd,x_definition_id='SYNTH-X',y_definition_id='SYNTH-Y',x_unit='synthetic_x_unit',y_unit='synthetic_y_unit',definition_version='synthetic-v1',data_origin='SYNTHETIC',split='HOLDOUT',protocol_frozen_at=iso(T),split_start=iso(T+timedelta(days=1)),split_end=iso(T+timedelta(days=900)),evaluation_cutoff=iso(T+timedelta(days=1000)),gates={k:True for k in GATES})
    rows=[]; sx=1 if xd=='UP' else -1;sy=1 if yd=='UP' else -1
    for i,(x,y) in enumerate([(2*sx,2*sy),(3*sx,2*sy),(0,0),(0.5*sx,2*sy)]):
        t0=t+timedelta(days=i*2);out=t0+timedelta(minutes=h);r={k:s[k] for k in ('protocol_id','definition_version','x_definition_id','y_definition_id','x_unit','y_unit','scope_pair','regime','split','data_origin')};r.update(episode_id=f'ep-{i}',stratum_id='A',activation_gate=True,x_vintage='synth',y_reference_vintage='synth',y_outcome_vintage='synth',controls_vintage='synth',t0=iso(t0),x_observed_at=iso(t0),x_available_at=iso(t0),controls_available_at=iso(t0),y_reference_observed_at=iso(t0-timedelta(days=1)),y_reference_available_at=iso(t0-timedelta(days=1)),regime_available_at=iso(t0),gate_available_at=iso(t0),y_outcome_at=iso(out),y_outcome_available_at=iso(out),x_change=x,y_reference=0,y_outcome=y);rows.append(r)
    return s,rows
results=[]
def check(name,fid,s,rows,expected='PASS',expect=None):
    try:
        r=estimate(cat,s,rows);actual='PASS';detail=json.dumps(r,ensure_ascii=False)
        if expect and not expect(r):actual='WRONG_RESULT'
    except StudyError as e:actual='REJECT';detail=str(e)
    results.append({'Test_ID':f'T{len(results)+1:03}','Family_ID':fid,'Case':name,'Expected':expected,'Actual':actual,'Result':'PASS' if actual==expected else 'FAIL','Detail':detail})
for fid,f in cat.items():
    if f['path'] in ('CONDITIONAL','REGIME'):
        for xd in ('UP','DOWN'):
            for yd in ('UP','DOWN'):
                s,r=fixture(fid,xd,yd); sy=1 if yd=='UP' else -1
                check('synthetic '+xd+' → '+yd,fid,s,r,expect=lambda a,sy=sy:a['p_exposed']==1 and a['p_comparator_standardized']==.5 and a['risk_difference']==.5 and a['mean_change_difference']==sy and a['production_propagation'] is False)
    else:
        s,r=fixture(fid);check('route or definition refuses estimate',fid,s,r,'REJECT')
fid='M433B2F004';s,r=fixture(fid)
# Targeted negative tests on actual code path.
for name,modify in [
 ('no sandbox flag',lambda s,r:s.update(sandbox_only=False)),('missing gate',lambda s,r:s['gates'].pop('scope_validated')),('unknown scope',lambda s,r:s.update(scope_pair='other')),('wrong regime',lambda s,r:s.update(regime='unknown')),('unregistered horizon',lambda s,r:s.update(horizon_minutes=999)),('zero threshold',lambda s,r:s.update(x_threshold=0)),('NaN threshold',lambda s,r:s.update(y_threshold=float('nan'))),('duplicate episode',lambda s,r:r.append(copy.deepcopy(r[0]))),('future X',lambda s,r:r[0].update(x_available_at=iso(T+timedelta(days=20)))),('future controls',lambda s,r:r[0].update(controls_available_at=iso(T+timedelta(days=20)))),('future regime',lambda s,r:r[0].update(regime_available_at=iso(T+timedelta(days=20)))),('future activation',lambda s,r:r[0].update(gate_available_at=iso(T+timedelta(days=20)))),('future baseline',lambda s,r:r[0].update(y_reference_available_at=iso(T+timedelta(days=20)))),('future outcome vintage',lambda s,r:r[0].update(y_outcome_available_at=iso(T+timedelta(days=1100)))),('wrong horizon endpoint',lambda s,r:r[0].update(y_outcome_at=iso(T+timedelta(days=100)))),('missing lineage',lambda s,r:r[0].update(x_vintage='')),('unit mismatch',lambda s,r:r[0].update(y_unit='another')),('scope mismatch',lambda s,r:r[0].update(scope_pair='another')),('mixed split',lambda s,r:r[0].update(split='TRAIN')),('opposite exposure',lambda s,r:r[0].update(x_change=-2)),('unknown gate',lambda s,r:r[0].update(activation_gate=None)),('nonfinite x',lambda s,r:r[0].update(x_change=float('inf'))),('too few controls',lambda s,r:r.pop()),('no records',lambda s,r:r.clear()),('no timezone',lambda s,r:r[0].update(t0='2020-01-11T00:00:00')),('outcome crosses split',lambda s,r:s.update(split_end=iso(T+timedelta(days=16,minutes=1)))),('missing protocol freeze',lambda s,r:s.update(protocol_frozen_at=None)),('invalid split window',lambda s,r:s.update(split_start=iso(T-timedelta(days=1)))),('false metric gate',lambda s,r:s['gates'].update(metric_definitions_validated=False)),('mixed protocol',lambda s,r:r[0].update(protocol_id='other'))]:
    ss,rr=copy.deepcopy(s),copy.deepcopy(r);modify(ss,rr);check(name,fid,ss,rr,'REJECT')
# Multi-stratum weighted comparison; weight by exposed population, not comparator sizes.
ss,rr=fixture(fid); extra=copy.deepcopy(rr); 
for i,r in enumerate(extra):r['episode_id']='extra-'+str(i);r['stratum_id']='B';r['y_outcome']=0
rr+=extra; check('two strata: standardized contrast',fid,ss,rr,expect=lambda a:a['n_strata']==2 and a['n_exposed']==4 and a['risk_difference']==.25 and a['mean_change_difference']==-.5)

if __name__ == '__main__':
    failed=[x for x in results if x['Result'] != 'PASS']
    print(f'{len(results)-len(failed)}/{len(results)} synthetic tests passed')
    for r in failed: print(r)
    raise SystemExit(bool(failed))
