"""Run from the extracted archive: python test_forecast_sandbox_v0433b322.py
All values generated here are synthetic, NOT calibrated predictions.
"""
import csv, json, math, sys
from copy import deepcopy
from pathlib import Path
from datetime import datetime,timedelta,timezone
import forecast_sandbox_v0433b322 as f
C=f.load_catalog(); UTC=timezone.utc
BASE=datetime(2020,1,1,tzinfo=UTC)
def stamp(d):return d.isoformat()
def d(n):return BASE+timedelta(days=n)
def binding(p):return {k:p[k] for k in f.KEYS}
def fixture(family,track):
 a=C[family]['tracks'][track];h=a['horizons_days'][0];binary=a['score_kind']=='BINARY';p=dict(sandbox_only=True,data_origin='SYNTHETIC',family_id=family,track_id=track,scope_pair=C[family]['scope_pairs'][0],entity_id='SYNTHETIC_ENTITY',definition_id='SYNTHETIC_DEFINITION_V1',unit=a['unit'],label_kind=a['label_kind'],horizon_days=h,label_policy_id='SYNTHETIC_FIRST_FINALIZED',protocol_id=track+'-synthetic',model_id='SYNTHETIC_MODEL',model_version='1',baseline_id='SYNTHETIC_BASELINE',baseline_version='1',label_source_id='SYNTHETIC_LABEL',gates={k:True for k in f.GATES},train_end=stamp(d(h+2)),validation_end=stamp(d(2*h+6)),frozen_at=stamp(d(2*h+7)),test_start=stamp(d(2*h+8)),test_end=stamp(d(4*h+12)),evaluation_at=stamp(d(4*h+15)),embargo_days=1,log_epsilon=1e-6)
 p['development_manifest']=[dict(binding(p),episode_id='train-1',episode_group_id='train-group-1',split='TRAIN',issued_at=stamp(d(0)),window_end=stamp(d(h)),label_available_at=stamp(d(h+1))),dict(binding(p),episode_id='val-1',episode_group_id='val-group-1',split='VALIDATION',issued_at=stamp(d(h+3)),window_end=stamp(d(2*h+3)),label_available_at=stamp(d(2*h+4)))]
 fs=[];ls=[]
 for j,day in enumerate([2*h+8,3*h+9]):
  issue=d(day);end=d(day+h);pred,base,y=([(.8,.5,1),(.2,.5,0)] if binary else [(12,15,10),(18,15,20)])[j]
  r=dict(binding(p),forecast_id='f'+str(j),episode_id='test-'+str(j),episode_group_id='test-group-'+str(j),protocol_id=p['protocol_id'],model_id=p['model_id'],model_version='1',baseline_id=p['baseline_id'],baseline_version='1',issued_at=stamp(issue),locked_at=stamp(issue),baseline_issued_at=stamp(issue),window_start=stamp(issue),window_end=stamp(end),prediction=pred,baseline=base,model_features=[feature(issue,'model')],baseline_features=[feature(issue,'base')]);r['seal']=f.seal(r);fs.append(r)
  ls.append(dict(binding(p),forecast_id=r['forecast_id'],forecast_seal=r['seal'],episode_id=r['episode_id'],episode_group_id=r['episode_group_id'],status='RESOLVED',window_start=stamp(issue),window_end=stamp(end),source_id=p['label_source_id'],vintage_id='synthetic-v1',vintage_at=stamp(end),available_at=stamp(end+timedelta(hours=1)),first_seen_at=stamp(end+timedelta(hours=2)),value=y))
 return p,fs,ls

def feature(issue,name):
 return dict(lineage_id=name,source_id='SYNTHETIC_'+name,vintage_id='v1',vintage_at=stamp(issue-timedelta(hours=3)),available_at=stamp(issue-timedelta(hours=2)),first_seen_at=stamp(issue-timedelta(hours=1)),valid_at=stamp(issue-timedelta(days=1)),kind='OBSERVATION',derived_from_future_label=False,circular_target_derivation=False)

def close(a,b):assert math.isclose(a,b,abs_tol=1e-10), (a,b)
def reseal(r,l):r['seal']=f.seal(r);l['forecast_seal']=r['seal']
results=[]
def check(track,case,expected,fn):
 try:
  fn();actual='ACCEPTED';status='PASS' if expected=='ACCEPTED' else 'FAIL';detail='assertions passed' if status=='PASS' else 'invalid input accepted'
 except f.ForecastError as e:
  actual='REJECTED';status='PASS' if expected=='REJECTED' else 'FAIL';detail=str(e)
 except Exception as e:
  actual='ERROR';status='FAIL';detail=f'{type(e).__name__}: {e}'
 results.append(dict(Track_ID=track,Test=case,Expected=expected,Actual=actual,Status=status,Detail=detail))

def normal(p,fs,ls):
 r=f.score(C,p,fs,ls);assert r['n']==2 and r['production_policy']=='BLOCK_PENDING_TEST'
 if 'brier' in r:
  close(r['brier'],.04);close(r['baseline_brier'],.25);close(r['brier_skill'],.84);close(r['log_loss_clipped'],-math.log(.8));assert sum(b['n'] for b in r['reliability'])==2
 else:close(r['mae'],2);close(r['baseline_mae'],5);close(r['mae_skill'],.6);close(r['rmse'],2);close(r['bias'],0)

def mutate(p,fs,ls,case):
 p,fs,ls=deepcopy((p,fs,ls));r=fs[0];l=ls[0]
 if case=='future_model_feature':r['model_features'][0]['first_seen_at']=stamp(f.dt(r['issued_at'])+timedelta(seconds=1))
 elif case=='future_baseline_feature':r['baseline_features'][0]['available_at']=stamp(f.dt(r['issued_at'])+timedelta(seconds=1))
 elif case=='circular_signal':r['model_features'][0]['circular_target_derivation']=True
 elif case=='wrong_unit':r['unit']='bad-unit'
 elif case=='unresolved_label':l['status']='UNRESOLVED'
 elif case=='wrong_label_kind':l['label_kind']='LATER_OR_OBSERVED_WRONG'
 elif case=='label_after_eval':l['first_seen_at']=stamp(f.dt(p['evaluation_at'])+timedelta(days=1))
 elif case=='development_overlap':r['episode_group_id']=p['development_manifest'][0]['episode_group_id'];l['episode_group_id']=r['episode_group_id']
 elif case=='tampered':r['prediction']=.33 if p['unit']=='probability' else 99;return f.score(C,p,fs,ls)
 elif case=='missing_label':return f.score(C,p,fs,ls[:1])
 elif case=='invalid_value':r['prediction']=1.1 if p['unit']=='probability' else 'not-numeric'
 elif case=='bad_label':l['value']=True
 elif case=='label_wrong_version':l['forecast_seal']='wrong';return f.score(C,p,fs,ls)
 else:raise RuntimeError(case)
 reseal(r,l);return f.score(C,p,fs,ls)

for family,model in C.items():
 for track in model['tracks']:
  p,fs,ls=fixture(family,track)
  check(track,'paired score matches hand calculation','ACCEPTED',lambda:normal(p,fs,ls))
  for case in ('future_model_feature','future_baseline_feature','circular_signal','wrong_unit','unresolved_label','wrong_label_kind','label_after_eval','development_overlap','tampered','missing_label','invalid_value','bad_label','label_wrong_version'):
   check(track,case,'REJECTED',lambda case=case:mutate(p,fs,ls,case))

p,fs,ls=fixture('M433B2F011','P322-011-launch')
def extra(case):
 p1,ff,ll=deepcopy((p,fs,ls));r=ff[0];l=ll[0]
 if case=='bad_scope':p1['scope_pair']='NOT_IN_GRAPH'
 elif case=='bad_horizon':p1['horizon_days']=999
 elif case=='unknown_track':p1['track_id']='UNKNOWN'
 elif case=='missing_gate':p1['gates']['pit_lineage_reviewed']=False
 elif case=='zero_denominator':
  for rr,lr in zip(ff,ll):rr['baseline']=lr['value'];reseal(rr,lr)
  out=f.score(C,p1,ff,ll);assert out['brier_skill'] is None;return
 elif case=='log_clip':
  r['prediction']=0;reseal(r,l);out=f.score(C,p1,ff,ll);assert out['clipped_count']==1;close(out['log_loss_clipped'],(-math.log(p1['log_epsilon'])-math.log(.8))/2);return
 elif case=='future_valid_forecast_allowed':
  r['model_features'][0].update(kind='FORECAST',valid_at=r['window_end']);reseal(r,l);normal(p1,ff,ll);return
 elif case=='future_observation':r['model_features'][0]['valid_at']=r['window_end']
 elif case=='naive_timestamp':r['issued_at']='2021-01-01T10:00:00'
 elif case=='late_baseline':r['baseline_issued_at']=stamp(f.dt(r['issued_at'])+timedelta(hours=1))
 elif case=='duplicate_episode':ff[1]['episode_id']=r['episode_id'];ll[1]['episode_id']=r['episode_id'];reseal(ff[1],ll[1])
 elif case=='duplicate_group':ff[1]['episode_group_id']=r['episode_group_id'];ll[1]['episode_group_id']=r['episode_group_id'];reseal(ff[1],ll[1])
 elif case=='overlap_windows':
  r2,l2=ff[1],ll[1];r2.update(issued_at=r['issued_at'],locked_at=r['locked_at'],baseline_issued_at=r['baseline_issued_at'],window_start=r['window_start'],window_end=r['window_end'],model_features=deepcopy(r['model_features']),baseline_features=deepcopy(r['baseline_features']));l2.update(window_start=l['window_start'],window_end=l['window_end'],vintage_at=l['vintage_at'],available_at=l['available_at'],first_seen_at=l['first_seen_at']);reseal(r2,l2)
 elif case=='orphan_outcome':ll.append(dict(l,forecast_id='orphan'))
 elif case=='duplicate_outcome':ll.append(deepcopy(l))
 elif case=='development_leakage':p1['development_manifest'][0]['label_available_at']=p1['frozen_at']
 elif case=='cross_split_group':p1['development_manifest'][1]['episode_group_id']=p1['development_manifest'][0]['episode_group_id']
 elif case=='bad_embargo':p1['embargo_days']=p1['horizon_days']*4
 elif case=='wrong_label_source':l['source_id']='wrong'
 elif case=='wrong_baseline_version':r['baseline_version']='new'
 elif case=='late_lock':r['locked_at']=stamp(f.dt(r['issued_at'])+timedelta(seconds=1))
 elif case=='pre_window_label':l['vintage_at']=r['issued_at']
 elif case=='duplicate_lineage':r['model_features'].append(deepcopy(r['model_features'][0]))
 elif case=='empty_feature_lineage':r['baseline_features']=[]
 elif case=='empty_development':p1['development_manifest']=[]
 elif case=='future_label_derivation':r['model_features'][0]['derived_from_future_label']=True
 else:raise RuntimeError(case)
 reseal(r,l);return f.score(C,p1,ff,ll)
for case in ('bad_scope','bad_horizon','unknown_track','missing_gate','zero_denominator','log_clip','future_valid_forecast_allowed','future_observation','naive_timestamp','late_baseline','duplicate_episode','duplicate_group','overlap_windows','orphan_outcome','duplicate_outcome','development_leakage','cross_split_group','bad_embargo','wrong_label_source','wrong_baseline_version','late_lock','pre_window_label','duplicate_lineage','empty_feature_lineage','empty_development','future_label_derivation'):
 check('GLOBAL',case,'ACCEPTED' if case in ('zero_denominator','log_clip','future_valid_forecast_allowed') else 'REJECTED',lambda case=case:extra(case))
issue=d(10);sc=[dict(scenario_id='launch',context_id='SYNTHETIC',unit='units',weight=.6,event=1,conditional_mean=100,features=[feature(issue,'launch')]),dict(scenario_id='no-launch',context_id='SYNTHETIC',unit='units',weight=.4,event=0,conditional_mean=0,features=[feature(issue,'no-launch')])]
def mix(case):
 rows=deepcopy(sc);attest=True
 if case=='weights_not_one':rows[0]['weight']=.9
 elif case=='negative_weight':rows[1]['weight']=-.4
 elif case=='duplicate_scenario':rows[1]['scenario_id']=rows[0]['scenario_id']
 elif case=='wrong_unit':rows[1]['unit']='other'
 elif case=='future_weight_source':rows[0]['features'][0]['first_seen_at']=stamp(issue+timedelta(days=1))
 elif case=='partition_unreviewed':attest=False
 elif case=='zero_event':rows[0]['weight']=0;rows[1]['weight']=1
 elif case=='nonzero_no_event':rows[1]['conditional_mean']=20
 elif case=='all_event':rows[0]['weight']=1;rows[1]['weight']=0
 elif case=='invalid_event':rows[0]['event']=True
 elif case=='bad_conditional':rows[0]['conditional_mean']='missing'
 r=f.scenarios(rows,stamp(issue),context_id='SYNTHETIC',unit='units',partition_reviewed=attest)
 if case=='normal':close(r['event_probability'],.6);close(r['expected_value'],60);close(r['conditional_mean_given_event'],100);close(r['conditional_mean_given_no_event'],0)
 elif case=='zero_event':assert r['conditional_mean_given_event'] is None;close(r['expected_value'],0)
 elif case=='all_event':assert r['conditional_mean_given_no_event'] is None;close(r['expected_value'],100)
 elif case=='nonzero_no_event':close(r['expected_value'],68);close(r['conditional_mean_given_no_event'],20)
for case in ('normal','weights_not_one','negative_weight','duplicate_scenario','wrong_unit','future_weight_source','partition_unreviewed','zero_event','nonzero_no_event','all_event','invalid_event','bad_conditional'):
 check('SCENARIOS',case,'ACCEPTED' if case in ('normal','zero_event','nonzero_no_event','all_event') else 'REJECTED',lambda case=case:mix(case))
if __name__=='__main__':
 failed=[r for r in results if r['Status']!='PASS'];print(f'{len(results)-len(failed)}/{len(results)} PASS')
 for r in failed:print(r)
 if '--write-fixture' in sys.argv:
  dest=Path(__file__).parent
  with (dest/'synthetic_tests_v0433b322.csv').open('w',encoding='utf-8-sig',newline='') as h:
   wr=csv.DictWriter(h,fieldnames=list(results[0]));wr.writeheader();wr.writerows(results)
  demos=[]
  for fam,track in [('M433B2F011','P322-011-launch'),('M433B2F118','P322-118-revenue'),('M433B2F191','P322-191-irrigation')]:
   p,fs,ls=fixture(fam,track);demos.append(dict(protocol=p,forecasts=fs,outcomes=ls,result=f.score(C,p,fs,ls)))
  (dest/'synthetic_fixture_v0433b322.json').write_text(json.dumps({'examples':demos,'scenario':{'rows':sc,'issued_at':stamp(issue),'result':f.scenarios(sc,stamp(issue),context_id='SYNTHETIC',unit='units',partition_reviewed=True)}},ensure_ascii=False,indent=2),encoding='utf-8')
 sys.exit(bool(failed))
