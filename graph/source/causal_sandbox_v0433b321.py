"""Isolated descriptive study harness. No graph writes, no causal identification,
no probabilities or coefficients persisted. Requires externally reviewed study metadata.
All estimates are descriptive, not validated causal effects. Standard library only.
"""
import json, math
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

class StudyError(ValueError):
    pass

def need(ok, message):
    if not ok:
        raise StudyError(message)

def dt(value):
    try:
        d = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except (ValueError, TypeError, AttributeError) as e:
        raise StudyError('invalid timestamp') from e
    need(d.tzinfo is not None and d.utcoffset() is not None, 'timezone required')
    return d

def number(v, name):
    need(type(v) in (int,float) and math.isfinite(v), 'finite numeric '+name)
    return float(v)

def positive(v,name):
    v=number(v,name); need(v>0, name+' must be positive'); return v

def load_catalog(path=None):
    return json.loads(Path(path or Path(__file__).with_name('causal_catalog_v0433b321.json')).read_text(encoding='utf-8'))

GATES=('scope_validated','metric_definitions_validated','activation_criteria_reviewed','identification_design_reviewed','pit_lineage_reviewed','dedup_reviewed')

def estimate(catalog, study, rows):
    """Exposed-weighted within-stratum descriptive risk/mean differences.
    Study metadata is an attestation, not a proof of calibration. A record is one
    nonduplicated episode for exactly one frozen study/stratum/scope/regime/horizon.
    The chosen outcome direction need not match legacy slope; test both signs.
    Thresholds and minimum counts must be supplied, not inferred from holdout data.
    """
    need(study.get('sandbox_only') is True, 'sandbox_only required')
    f=catalog.get(study.get('family_id')); need(f is not None,'unknown family')
    need(f['path'] in ('CONDITIONAL','REGIME'),'family routed or definition blocked')
    need(all(study.get('gates',{}).get(k) is True for k in GATES),'study gates incomplete')
    for k in ('protocol_id','x_definition_id','y_definition_id','x_unit','y_unit','definition_version','data_origin'):
        need(isinstance(study.get(k),str) and bool(study[k].strip()),'missing '+k)
    need(study.get('split') in ('TRAIN','HOLDOUT'),'invalid split')
    need(study.get('scope_pair') in f['scope_pairs'],'scope pair not in family')
    need(study.get('regime') in f['regimes'],'unknown regime')
    h=study.get('horizon_minutes'); need(type(h) is int and h in f['horizon_minutes'],'unregistered test horizon')
    xd=study.get('x_direction'); yd=study.get('y_direction'); need(xd in ('UP','DOWN') and yd in ('UP','DOWN'),'direction required')
    sx=1 if xd=='UP' else -1; sy=1 if yd=='UP' else -1
    tx=positive(study.get('x_threshold'),'x_threshold'); ty=positive(study.get('y_threshold'),'y_threshold')
    minimum=study.get('min_per_arm_per_stratum'); need(type(minimum) is int and minimum>=2,'min_per_arm_per_stratum >= 2 required (technical floor only)')
    frozen=dt(study.get('protocol_frozen_at')); cutoff=dt(study.get('evaluation_cutoff')); need(frozen<=cutoff,'protocol frozen after cutoff')
    # Windows are explicitly disjoint and must be fixed in the protocol.
    start=dt(study.get('split_start')); end=dt(study.get('split_end')); need(frozen<=start<end<=cutoff,'invalid split window')
    seen=set(); group=defaultdict(lambda:{'exposed':[],'control':[]})
    for r in rows:
        for k in ('protocol_id','definition_version','x_definition_id','y_definition_id','x_unit','y_unit','scope_pair','regime','split','data_origin'):
            need(r.get(k)==study[k],'mixed/mismatched '+k)
        need(r.get('activation_gate') is True,'episode activation gate false or unknown')
        for k in ('episode_id','stratum_id','x_vintage','y_reference_vintage','y_outcome_vintage','controls_vintage'):
            need(isinstance(r.get(k),str) and bool(r[k].strip()),'missing '+k)
        eid=r['episode_id']; need(eid not in seen,'duplicate episode'); seen.add(eid)
        t=dt(r.get('t0')); need(start<=t<end,'episode outside split')
        for k in ('x_available_at','controls_available_at','y_reference_available_at','regime_available_at','gate_available_at'):
            need(dt(r.get(k))<=t,'future input '+k)
        need(dt(r.get('x_observed_at'))<=dt(r['x_available_at']),'x observation after availability')
        need(dt(r.get('y_reference_observed_at'))<=dt(r['y_reference_available_at'])<=t,'invalid baseline reference')
        out=dt(r.get('y_outcome_at')); need(out==t+timedelta(minutes=h),'wrong outcome horizon')
        need(out<=end,'outcome crosses split boundary')
        need(out<=dt(r.get('y_outcome_available_at'))<=cutoff,'outcome not available by evaluation cutoff')
        x=number(r.get('x_change'),'x_change'); dy=number(r.get('y_outcome'),'y_outcome')-number(r.get('y_reference'),'y_reference')
        need(math.isfinite(dy),'nonfinite outcome change')
        arm='exposed' if sx*x>=tx else 'control' if abs(x)<tx else None
        need(arm is not None,'opposite exposure; separate direction study')
        group[r['stratum_id']][arm].append((int(sy*dy>=ty),dy))
    need(bool(group),'no episodes')
    for g in group.values():
        need(min(len(g['exposed']),len(g['control']))>=minimum,'insufficient overlap/counts in stratum')
    n=sum(len(g['exposed']) for g in group.values()); n0=sum(len(g['control']) for g in group.values())
    mean=lambda seq,j: math.fsum(t[j] for t in seq)/len(seq)
    avg=lambda arm,j: math.fsum(len(g['exposed'])/n*mean(g[arm],j) for g in group.values())
    p1,p0=avg('exposed',0),avg('control',0); y1,y0=avg('exposed',1),avg('control',1)
    return {'status':'DESCRIPTIVE_SANDBOX_ONLY','n_exposed':n,'n_control':n0,'n_strata':len(group),'p_exposed':p1,'p_comparator_standardized':p0,'risk_difference':p1-p0,'mean_change_exposed':y1,'mean_change_comparator_standardized':y0,'mean_change_difference':y1-y0,'causal_effect_validated':False,'production_propagation':False}
