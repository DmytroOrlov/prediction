"""Forecast verification sandbox; no training, causal inference or graph writes.
Only standard library. All times/lineage and freeze statements are supplied
by caller, not authenticated. No real-world forecasts or probabilities embedded.
"""
from datetime import datetime, timedelta
from pathlib import Path
from statistics import fmean
import hashlib, json, math
class ForecastError(ValueError): pass

def need(ok,msg):
    if not ok: raise ForecastError(msg)

def req(d,key):
    need(isinstance(d,dict) and key in d,'missing '+key); return d[key]

def text(d,key):
    x=req(d,key); need(isinstance(x,str) and bool(x.strip()),'empty '+key); return x

def dt(x):
    try: d=datetime.fromisoformat(x.replace('Z','+00:00'))
    except (ValueError,TypeError,AttributeError) as e: raise ForecastError('invalid timestamp') from e
    need(d.tzinfo is not None and d.utcoffset() is not None,'timezone required'); return d

def at(d,k): return dt(req(d,k))

def num(x,name):
    try: valid=type(x) in (int,float) and math.isfinite(x)
    except OverflowError: valid=False
    need(valid,'finite numeric '+name); return float(x)

def prob(x,name):
    v=num(x,name);need(0<=v<=1,'probability out of range '+name);return v

def listof(x,name): need(isinstance(x,list),name+' must be list');return x

def load_catalog(path=None):
    return json.loads(Path(path or Path(__file__).with_name('forecast_catalog_v0433b322.json')).read_text(encoding='utf-8'))

def seal(record):
    """Content digest, not a trusted timestamp or digital signature."""
    try: b=json.dumps({k:v for k,v in record.items() if k!='seal'},sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode('utf-8')
    except (TypeError,ValueError) as e: raise ForecastError('not canonical JSON') from e
    return hashlib.sha256(b).hexdigest()

GATES=('metric_binding_reviewed','scope_binding_reviewed','baseline_frozen','label_policy_frozen','pit_lineage_reviewed','episode_dedup_reviewed','split_manifest_reviewed','independent_label_reviewed')
KEYS=('track_id','scope_pair','entity_id','definition_id','unit','label_kind','horizon_days','label_policy_id')

def match(d,p):
    for k in KEYS: need(req(d,k)==req(p,k),'binding mismatch '+k)

def protocol(c,p):
    need(p.get('sandbox_only') is True,'sandbox only');need(p.get('data_origin')=='SYNTHETIC' or p.get('data_origin')=='HISTORICAL_UNVERIFIED','data origin required')
    f=c.get(text(p,'family_id'));need(f is not None,'unknown family')
    tr=f['tracks'].get(text(p,'track_id'));need(tr is not None,'unknown track')
    need(text(p,'scope_pair') in f['scope_pairs'],'scope not in family')
    need(req(p,'label_kind')==tr['label_kind'],'wrong label kind');need(req(p,'unit')==tr['unit'],'wrong unit')
    h=req(p,'horizon_days');need(type(h) is int and h in tr['horizons_days'],'unsupported candidate horizon')
    for k in ('protocol_id','entity_id','definition_id','label_policy_id','model_id','model_version','baseline_id','baseline_version','label_source_id'):text(p,k)
    need(p['model_id']!=p['baseline_id'],'baseline must be separate')
    need(all(p.get('gates',{}).get(k) is True for k in GATES),'protocol gates incomplete')
    train,valid,freeze,start,end,ev=(at(p,k) for k in ('train_end','validation_end','frozen_at','test_start','test_end','evaluation_at'))
    need(train<valid<=freeze<=start<end<=ev,'nonchronological split')
    embargo=req(p,'embargo_days');need(type(embargo) is int and embargo>=0,'invalid embargo')
    need(train+timedelta(days=embargo)<=valid and valid+timedelta(days=embargo)<=start,'embargo violated')
    epsilon=num(req(p,'log_epsilon'),'epsilon');need(0<epsilon<0.5 and 1-epsilon<1,'invalid epsilon')
    hist=listof(req(p,'development_manifest'),'development manifest');groups=set();seen=set();counts={'TRAIN':0,'VALIDATION':0}
    for r in hist:
        match(r,p);eid=text(r,'episode_id');group=text(r,'episode_group_id');need(eid not in seen,'duplicate development episode');seen.add(eid)
        split=req(r,'split');need(split in counts,'unknown development split');counts[split]+=1
        need((group,'VALIDATION' if split=='TRAIN' else 'TRAIN') not in groups,'development group crosses split');groups.add((group,split))
        iss,out,available=(at(r,k) for k in ('issued_at','window_end','label_available_at'))
        need(out==iss+timedelta(days=h) and out<=available,'development window or label invalid')
        if split=='TRAIN': need(available<=train,'training label after train cutoff')
        else: need(iss>=train+timedelta(days=embargo) and available<=valid,'validation overlaps training or after cutoff')
    need(all(counts.values()),'both development splits required')
    return tr, freeze,start,end,ev,seen,{g for g,_ in groups}

def lineage(items,issue,role):
    items=listof(items,role+' features');need(bool(items),role+' feature lineage empty');ids=set()
    for f in items:
        ident=text(f,'lineage_id');need(ident not in ids,'duplicate lineage ID');ids.add(ident)
        text(f,'source_id');text(f,'vintage_id')
        vintage,available,first,observation=(at(f,k) for k in ('vintage_at','available_at','first_seen_at','valid_at'))
        need(vintage<=available<=first<=issue,'feature is not PIT available')
        kind=req(f,'kind');need(kind in ('OBSERVATION','FORECAST','PLAN'),'invalid feature kind')
        if kind=='OBSERVATION':need(observation<=vintage,'future observation')
        need(f.get('derived_from_future_label') is False,'target leakage attestation missing or failed')
        need(f.get('circular_target_derivation') is False,'circular target derivation')
    return ids

def score(c,p,forecasts,outcomes):
    """Paired held-out forecast scores for exactly one fixed track/scope/entity/horizon.
    No training; no confidence intervals or claims of independent errors. All supplied
    forecasts must resolve; unresolved/partial labels raise rather than silently drop.
    Development manifest is a declaration; metadata checks do not prove PIT integrity.
    """
    tr,freeze,start,end,ev,dev,groups=protocol(c,p); forecasts=listof(forecasts,'forecasts');outcomes=listof(outcomes,'outcomes');need(bool(forecasts),'empty test')
    labs={}
    for l in outcomes:
        match(l,p);key=text(l,'forecast_id');need(key not in labs,'duplicate outcome');labs[key]=l
    seen=set();ep=set();testgroups=set();windows=[];pred=[];base=[];actual=[];rows=[]
    for r in forecasts:
        match(r,p);fid=text(r,'forecast_id');need(fid not in seen,'duplicate forecast ID');seen.add(fid)
        need(req(r,'seal')==seal(r),'forecast digest mismatch')
        need(req(r,'protocol_id')==p['protocol_id'],'protocol mismatch')
        need(req(r,'model_id')==p['model_id'] and req(r,'model_version')==p['model_version'],'model mismatch')
        need(req(r,'baseline_id')==p['baseline_id'] and req(r,'baseline_version')==p['baseline_version'],'baseline mismatch')
        eid=text(r,'episode_id');group=text(r,'episode_group_id');need(eid not in ep and eid not in dev,'duplicate or development episode');ep.add(eid)
        need(group not in groups and group not in testgroups,'duplicate or development group');testgroups.add(group)
        issue,locked,bissue,ws,we=(at(r,k) for k in ('issued_at','locked_at','baseline_issued_at','window_start','window_end'))
        need(freeze<=issue and start<=issue<end and issue==locked==bissue==ws,'forecast/baseline not locked at common test origin')
        need(we==ws+timedelta(days=p['horizon_days']) and we<=end,'test horizon or window invalid')
        windows.append((ws,we));lineage(req(r,'model_features'),issue,'model');lineage(req(r,'baseline_features'),issue,'baseline')
        l=labs.get(fid);need(l is not None,'unresolved forecast; no outcome')
        need(req(l,'forecast_seal')==r['seal'],'outcome linked to different forecast version')
        need(req(l,'episode_id')==eid and req(l,'episode_group_id')==group,'outcome episode mismatch')
        need(req(l,'status')=='RESOLVED','unresolved or censored outcome')
        need(at(l,'window_end')==we and at(l,'window_start')==ws,'outcome window mismatch')
        need(req(l,'source_id')==p['label_source_id'],'label source mismatch');text(l,'vintage_id')
        lv,la,lf=(at(l,k) for k in ('vintage_at','available_at','first_seen_at'))
        need(we<=lv<=la<=lf<=ev,'label not finalized/available at evaluation cutoff')
        if tr['score_kind']=='BINARY':
            v=prob(req(r,'prediction'),'model');b=prob(req(r,'baseline'),'baseline');y=req(l,'value');need(type(y) is int and y in (0,1),'binary label must be integer 0 or 1')
        else:v=num(req(r,'prediction'),'model');b=num(req(r,'baseline'),'baseline');y=num(req(l,'value'),'label')
        pred.append(v);base.append(b);actual.append(y);rows.append({'forecast_id':fid,'episode_id':eid,'prediction':v,'baseline':b,'actual':y})
    need(set(labs)==seen,'orphan outcome');windows.sort();need(all(a[1]<=b[0] for a,b in zip(windows,windows[1:])),'overlapping test windows; cluster or choose one origin externally')
    result={'protocol_id':p['protocol_id'],'track_id':p['track_id'],'n':len(rows),'data_origin':p['data_origin'],'production_policy':'BLOCK_PENDING_TEST','rows':rows}
    if tr['score_kind']=='BINARY':
        eps=p['log_epsilon']
        def calc(v):
            bs=fmean((x-y)**2 for x,y in zip(v,actual));ll=fmean(-math.log(max(eps,min(1-eps,x)) if y else 1-max(eps,min(1-eps,x))) for x,y in zip(v,actual));return bs,ll,sum(x<eps or x>1-eps for x in v)
        bs,ll,nc=calc(pred);bb,bl,bc=calc(base)
        bins=[]
        for k in range(10):
            pairs=[(x,y) for x,y in zip(pred,actual) if min(int(x*10),9)==k]
            bins.append({'lower':k/10,'upper':(k+1)/10,'n':len(pairs),'mean_probability':fmean(x for x,y in pairs) if pairs else None,'observed_rate':fmean(y for x,y in pairs) if pairs else None})
        result.update(brier=bs,baseline_brier=bb,brier_skill=None if bb==0 else 1-bs/bb,log_loss_clipped=ll,baseline_log_loss_clipped=bl,log_epsilon=eps,clipped_count=nc,baseline_clipped_count=bc,event_rate=fmean(actual),reliability=bins)
    else:
        def calc(v):
            d=[x-y for x,y in zip(v,actual)];need(all(math.isfinite(x) for x in d),'nonfinite error');n=len(d);return math.fsum(abs(x)/n for x in d),math.hypot(*(x/math.sqrt(n) for x in d)),math.fsum(x/n for x in d)
        mae,rmse,bias=calc(pred);bm,br,bi=calc(base)
        result.update(mae=mae,baseline_mae=bm,mae_skill=None if bm==0 else 1-mae/bm,rmse=rmse,baseline_rmse=br,bias=bias,baseline_bias=bi)
    return result

def scenarios(rows,issue_at,*,context_id,unit,partition_reviewed):
    """Isolated mixture of mutually exclusive, exhaustive scenarios. Values and
    weights are externally supplied assumptions, not estimated by this function.
    Scenario event is a binary condition; numeric value is conditional expected
    outcome in that scenario. No independence or causal effect is inferred.
    """
    need(partition_reviewed is True,'scenario partition not reviewed');need(isinstance(context_id,str) and context_id.strip() and isinstance(unit,str) and unit.strip(),'scenario context and unit required');issue=dt(issue_at);rows=listof(rows,'scenario rows');need(bool(rows),'empty scenario set')
    ids=set();ws=[];values=[];flags=[]
    for r in rows:
        ident=text(r,'scenario_id');need(ident not in ids,'duplicate scenario');ids.add(ident)
        need(req(r,'context_id')==context_id and req(r,'unit')==unit,'scenario context or unit mismatch')
        lineage(req(r,'features'),issue,'scenario');w=prob(req(r,'weight'),'weight');v=num(req(r,'conditional_mean'),'conditional mean');flag=req(r,'event');need(type(flag) is int and flag in (0,1),'scenario event must be 0 or 1')
        ws.append(w);values.append(v);flags.append(flag)
    need(math.isclose(math.fsum(ws),1,rel_tol=0,abs_tol=1e-10),'scenario weights must sum to 1')
    total=math.fsum(ws); yes=math.fsum(w for w,f in zip(ws,flags) if f); no=math.fsum(w for w,f in zip(ws,flags) if not f)
    p=yes/total; cond=math.fsum(w*v for w,v,f in zip(ws,values,flags) if f); other=math.fsum(w*v for w,v,f in zip(ws,values,flags) if not f); m=math.fsum([cond,other])/total
    need(math.isfinite(m),'nonfinite mixture')
    return {'event_probability':p,'expected_value':m,'conditional_mean_given_event':cond/yes if yes else None,'conditional_mean_given_no_event':other/no if no else None,'production_policy':'BLOCK_PENDING_TEST','weight_status':'EXTERNAL_ASSUMPTIONS_NOT_CALIBRATED'}
