"""Synthetic audit only: chronological checks and selection diagnostics, not causal estimates."""
from datetime import datetime, timedelta
from pathlib import Path
import json

CATALOG = json.loads(Path(__file__).with_name('direction_catalog_v0433b333.json').read_text(encoding='utf-8'))
FAMILIES = {r['Family_ID']: r for r in CATALOG['families']}
BINDINGS = {r['Binding_ID']: r for r in CATALOG['bindings']}

def _time(s):
    if not isinstance(s,str): raise ValueError('timestamp required')
    try: t=datetime.fromisoformat(s.replace('Z','+00:00'))
    except ValueError: raise ValueError('invalid timestamp') from None
    if t.utcoffset() is None: raise ValueError('timezone required')
    return t

def _id(s):
    if not isinstance(s,str) or not s.strip(): raise ValueError('nonempty id required')
    return s

def _binary(v):
    if type(v) is not int or v not in (0,1): raise ValueError('binary integer required')
    return v

def _binding(family,binding):
    if family not in FAMILIES or binding not in BINDINGS or BINDINGS[binding]['Family_ID']!=family:
        raise ValueError('unknown/mismatched binding')
    return FAMILIES[family]

def _record_time(r,cut):
    t,a,f=map(_time,[r['event_time'],r['available_at'],r['first_seen_at']])
    if not t<=a<=f<=cut: raise ValueError('invalid chronology or future information')
    _id(r['source_id']); _id(r['record_id']); _id(r['vintage'])
    return t

def audit_order(family_id,binding_id,cutoff,records):
    """One event per stage per declared entity/episode; compare only observed occurrence times.
    No inference from announcement time or from missing records. Strict order, equality unresolved.
    """
    fam=_binding(family_id,binding_id); cut=_time(cutoff)
    groups={}; keys=set()
    if not records: raise ValueError('empty records')
    for r in records:
        if r['binding_id']!=binding_id: raise ValueError('mixed context')
        if r['stage'] not in fam['stage_codes']: raise ValueError('unknown stage')
        if r['kind']!=fam['stage_codes'][r['stage']]: raise ValueError('wrong information/occurrence kind')
        t=_record_time(r,cut)
        key=(_id(r['source_id']),_id(r['record_id']),_id(r['vintage']))
        if key in keys: raise ValueError('duplicate record')
        keys.add(key)
        g=groups.setdefault((_id(r['entity_id']),_id(r['episode_id'])),{})
        if r['stage'] in g: raise ValueError('duplicate stage; resolve revisions first')
        g[r['stage']]=t
    out=[]
    for (entity,episode),g in sorted(groups.items()):
        for p in fam['order_checks']:
            a,b=p['before'],p['after']
            if a not in g or b not in g: status='MISSING_STAGE'
            elif g[a]==g[b]: status='SAME_TIME_UNRESOLVED'
            elif g[a]<g[b]: status='ORDER_CONSISTENT'
            else: status='ORDER_CONFLICT' if p['rule']=='PREREQUISITE' else 'ALTERNATIVE_ORDER'
            out.append(dict(entity_id=entity,episode_id=episode,before=a,after=b,rule=p['rule'],status=status))
    return {'checks':out,'causal_identification':'NOT_ESTABLISHED','production_policy':'BLOCK_PENDING_TEST'}

def cohort_diagnostic(family_id,binding_id,protocol,rows,cutoff):
    """Fixed baseline binary exposure and first event in a fixed window; synthetic descriptive rates.
    Explicit pre-frozen unit roster; rows for every eligible unit, including unknown outcomes.
    Unknowns yield worst-case bounds, not imputed zeros. Selected subgroup diagnostic only.
    """
    _binding(family_id,binding_id); cut=_time(cutoff)
    start=_time(protocol['index_at']); frozen=_time(protocol['frozen_at'])
    if frozen>start or start>=cut: raise ValueError('protocol not frozen at baseline')
    days=protocol['horizon_days']
    if type(days) is not int or days<=0: raise ValueError('positive integer horizon required')
    end=start+timedelta(days=days)
    if end>cut: raise ValueError('unmatured cohort')
    for k in ('protocol_id','exposure_definition','outcome_definition','selection_definition'):_id(protocol[k])
    roster=protocol['eligible_ids']
    if not isinstance(roster,list) or not roster or len(set(map(_id,roster)))!=len(roster): raise ValueError('invalid roster')
    seen=set(); provenance=set(); clean=[]
    for r in rows:
        uid=_id(r['unit_id'])
        if uid in seen or uid not in roster: raise ValueError('duplicate or unregistered unit')
        seen.add(uid)
        if r['binding_id']!=binding_id: raise ValueError('mixed context')
        if _time(r['eligibility_known_at'])>frozen: raise ValueError('future eligibility')
        if _time(r['index_at'])!=start: raise ValueError('misaligned time zero')
        exposure=_binary(r['exposure'])
        ex=r['exposure_record']; _record_time(ex,start)
        xkey=(_id(ex['source_id']),_id(ex['record_id']),_id(ex['vintage']))
        if xkey in provenance: raise ValueError('reused exposure record')
        provenance.add(xkey)
        state=r['outcome_status']; outcome=r['outcome']; obs=r['outcome_record']
        t=_record_time(obs,cut)
        okey=(_id(obs['source_id']),_id(obs['record_id']),_id(obs['vintage']))
        if okey in provenance: raise ValueError('reused outcome record')
        provenance.add(okey)
        if not start<t<=end: raise ValueError('outcome outside follow-up')
        if state=='OBSERVED':
            outcome=_binary(outcome)
            if outcome==0 and t!=end: raise ValueError('premature non-event')
        elif state in ('CENSORED','UNKNOWN','COMPETING_UNRESOLVED'):
            if outcome is not None: raise ValueError('unknown outcome must be null')
        else: raise ValueError('unknown outcome status')
        sel=_binary(r['selected']); s=_time(r['selection_known_at'])
        if s>cut: raise ValueError('selection time invalid')
        clean.append((exposure,outcome,sel,s>start))
    if seen!=set(roster): raise ValueError('missing registered units')
    def summary(data):
        groups={}
        for k in (0,1):
            ys=[y for x,y,_,_ in data if x==k]; n=len(ys); yes=ys.count(1); no=ys.count(0); u=n-yes-no
            groups[str(k)]={'n':n,'yes':yes,'no':no,'unknown':u,'observed_rate':yes/(yes+no) if yes+no else None,
                            'risk_lower':yes/n if n else None,'risk_upper':(yes+u)/n if n else None}
        a,b=groups['1'],groups['0']
        d=a['observed_rate']-b['observed_rate'] if a['observed_rate'] is not None and b['observed_rate'] is not None else None
        bounds=[a['risk_lower']-b['risk_upper'],a['risk_upper']-b['risk_lower']] if a['n'] and b['n'] else None
        return {'groups':groups,'complete_case_difference':d,'missing_outcome_bounds':bounds}
    full=summary(clean); selected=summary([x for x in clean if x[2]])
    a,b=full['complete_case_difference'],selected['complete_case_difference']
    return {'full':full,'selected':selected,'selected_minus_full':b-a if a is not None and b is not None else None,
            'post_baseline_selection_present':any(x[3] for x in clean),'causal_identification':'NOT_ESTABLISHED','production_policy':'BLOCK_PENDING_TEST'}
