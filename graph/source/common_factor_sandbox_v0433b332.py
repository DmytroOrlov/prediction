"""Synthetic-only common-factor ledger. No graph mutations or learned attribution."""
from datetime import datetime
from math import isfinite, fsum
import json
from pathlib import Path

CATALOG = Path(__file__).with_name('common_factor_catalog_v0433b332.json')

def _str(x):
    if not isinstance(x,str) or not x.strip() or x != x.strip(): raise ValueError('invalid identifier')
    return x

def _time(x):
    if not isinstance(x,str): raise ValueError('timestamp required')
    try: d=datetime.fromisoformat(x.replace('Z','+00:00'))
    except (ValueError,TypeError) as e: raise ValueError('invalid timestamp') from e
    if d.tzinfo is None or d.utcoffset() is None: raise ValueError('timezone required')
    return d

def _number(x):
    if isinstance(x,bool) or not isinstance(x,(int,float)) or not isfinite(x): raise ValueError('finite number required')
    return x

def _put_unique(store,key,value):
    if key in store and store[key]!=value: raise ValueError('conflicting identity')
    store[key]=value

def audit_episode(cutoff, roots, reports, attachments, catalog=None):
    """Roots and attachments must be explicitly supplied; never infer causal identity.
    Canonical event keys and provenance are asserted by caller (not authenticated).
    Reports may support multiple hypotheses; their number is not a shock amplitude.
    Only synthetic records are accepted. Returns unique counts and links, not effects.
    """
    t=_time(cutoff)
    if catalog is None: catalog=json.loads(CATALOG.read_text(encoding='utf-8'))
    bindings={b['Binding_ID']:b for b in catalog['bindings']}
    rd={}; keys={}; obs={}; origin_records={}; links={}
    for r in roots:
        if r['mode']!='SYNTHETIC': raise ValueError('only synthetic input')
        rid=_str(r['root_id']); key=(_str(r['anchor_namespace']),_str(r['anchor_id']))
        kind=r['kind']
        if kind not in ('WORLD_CANDIDATE','SHARED_INFORMATION'): raise ValueError('invalid root type')
        _str(r['origin_scope']); _str(r['factor_label'])
        onset=_time(r['onset']); published=_time(r['available_at']); registered=_time(r['registered_at'])
        if not onset<=published<=registered<=t: raise ValueError('root chronology / PIT')
        _put_unique(keys,key,rid); _put_unique(rd,rid,r.copy())
    for r in reports:
        if r['mode']!='SYNTHETIC': raise ValueError('only synthetic input')
        key=(_str(r['source_id']),_str(r['record_id']),_str(r['vintage']))
        oid=(_str(r['origin_namespace']),_str(r['origin_id']))
        if r['role'] not in ('OBSERVATION','FORECAST','MODEL_INPUT','COMMENTARY'): raise ValueError('invalid report role')
        _str(r['scope']); _str(r['metric']); _str(r['unit']); _str(r['period'])
        _number(r['value'])
        event=_time(r['observed_at']); pub=_time(r['published_at']); available=_time(r['available_at']); seen=_time(r['first_seen_at'])
        # For a forecast, observed_at is issue/observation time, not target period.
        if not event<=pub<=available<=seen<=t: raise ValueError('report chronology / PIT')
        _put_unique(obs,key,r.copy()); origin_records.setdefault(oid,set()).add(key)
    for a in attachments:
        rid=_str(a['root_id']); bid=_str(a['binding_id']); side=a['side']
        key=(_str(a['source_id']),_str(a['record_id']),_str(a['vintage']))
        if rid not in rd or bid not in bindings or key not in obs: raise ValueError('unknown reference')
        b=bindings[bid]; r=obs[key]; root=rd[rid]
        if side not in ('A','B','FACTOR'): raise ValueError('invalid side')
        if root['kind'] not in b['Allowed_root_kinds'].split('|'): raise ValueError('incompatible root kind')
        if a['mapping_status']!='EXPLICIT_SYNTHETIC' or not _str(a['mapping_reason']): raise ValueError('explicit mapping required')
        if not max(_time(root['registered_at']),_time(r['first_seen_at']))<=_time(a['linked_at'])<=t: raise ValueError('link chronology / PIT')
        # Cross-scope identity is deliberately not inferred from equal labels.
        if side=='FACTOR':
            if r['scope']!=root['origin_scope']: raise ValueError('factor scope mismatch')
        else:
            if r['scope']!=b['From_scope' if side=='A' else 'To_scope']: raise ValueError('endpoint scope mismatch')
            if r['metric']!=b['From_metric' if side=='A' else 'To_metric']: raise ValueError('endpoint metric mismatch')
        # A forecast can be attached as evidence of belief, never create a world root.
        if side=='FACTOR' and root['kind']=='WORLD_CANDIDATE' and r['role']!='OBSERVATION': raise ValueError('non-observation cannot support world factor as observation')
        _put_unique(links,(rid,bid,side,key),a.copy())
    # Roots are counted as declared candidates, not verified or statistically independent.
    return {'world_candidate_roots':sum(r['kind']=='WORLD_CANDIDATE' for r in rd.values()),
            'shared_information_roots':sum(r['kind']=='SHARED_INFORMATION' for r in rd.values()),
            'distinct_report_records':len(obs),'declared_origin_groups':len(origin_records),
            'explicit_attachments':len(links),'families_linked':sorted({bindings[k[1]]['Family_ID'] for k in links}),
            'root_ids':sorted(rd),'graph_writes':0,'causality_verified':False,
            'independent_shock_count':None,'effect':None,'policy':'BLOCK_PENDING_TEST'}

def joint_scenarios(rows):
    """Use explicit joint binary outcomes, not multiplication of marginal probabilities.
    Each row is a mutually exclusive joint atom with supplied weight, not estimated.
    """
    if not rows: raise ValueError('empty scenarios')
    ids=set(); weights=[]; joint=[]; aa=[]; bb=[]
    for r in rows:
        s=_str(r['scenario_id'])
        if s in ids: raise ValueError('duplicate scenario')
        ids.add(s); w=_number(r['weight'])
        if not 0<=w<=1: raise ValueError('invalid weight')
        a,b=r['A'],r['B']
        if type(a) is not bool or type(b) is not bool: raise ValueError('binary outcomes required')
        weights.append(w); aa.append(w*a); bb.append(w*b); joint.append(w*(a and b))
    if abs(fsum(weights)-1)>1e-10: raise ValueError('weights must sum to 1')
    p,q,j=fsum(aa),fsum(bb),fsum(joint)
    return {'p_A':p,'p_B':q,'p_joint':j,'p_either':p+q-j,'independence_comparator':p*q,
            'covariance':j-p*q,'status':'ILLUSTRATIVE_ONLY','graph_writes':0}
