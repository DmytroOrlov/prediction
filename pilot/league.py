"""Fixed-origin comparison of registered model outputs."""
from pathlib import Path
from datetime import datetime,timezone,date,timedelta
from collections import defaultdict
from statistics import mean
import json,math
from stream import atomic
from weekly import digest
from forecasts import reports
ROOT=Path(__file__).resolve().parent
MODELS={'hold':'Последнее значение','trend':'Продолжение изменения','mean':'Возврат к среднему','pilot':'Правило пилота','season':'Год назад'}
def load(p):
 return [json.loads(x) for x in p.read_text(encoding='utf8').splitlines()] if p.exists() else []
def offset(period,n):
 y,m=map(int,period.split('-'));a,b=divmod(y*12+m-1+n,12)
 return f'{a:04}-{b+1:02}'
def forecasts(base,delta,avg,pilot=None,season=None):
 values={'hold':base}
 if delta is not None:values['trend']=max(0,base+delta)
 if avg is not None:values['mean']=avg
 if pilot is not None:values['pilot']=pilot
 if season is not None:values['season']=season
 if not all(math.isfinite(v) and v>=0 for v in values.values()):raise ValueError('Некорректный уровень')
 return values
def monthly(history,period,target,metric):
 items=[history.get(offset(period,i),{}).get(metric) for i in [-2,-1,0]]
 prev=items[1];b=items[2]
 return (b-prev if None not in [b,prev] else None,mean(items) if None not in items else None,history.get(offset(target,-12),{}).get(metric))
def plan(c,t,features,history):
 pan='base_week' not in c
 if pan:
  k=c['metric'];b=c['base'][k];period=c['base']['period']
  if c['base']['hash']!=history.get(period,{}).get('hash'):return
  delta,avg,season=monthly(history,period,c['target'],k)
  n=3;source='pan';name='Океанские транзиты' if k=='traffic' else 'Время в водах канала'
  unit='проходов/сут' if k=='traffic' else 'ч'
  start=c['start'];url=c['source']
 else:
  k=c['key'];b=c['base'];source=c['src'];name=c['name'];unit=c['unit'];period=c['base_week']
  start=str(date.fromisoformat(c['target'])-timedelta(days=6));url=c['url']
  if source=='gas':delta=c['factor'];avg=b-delta/2;n=2
  else:
   if k not in features.get(c['sha256'],{}):return
   delta,avg=features[c['sha256']][k];n=4
  season=None
 if t.date().isoformat()>=start or datetime.fromisoformat(c['issued'])>t:return
 vals=forecasts(b,delta,avg,c['point'],season)
 if not {'trend','mean'}<=vals.keys():return
 return dict(id=c['id'],key=k,src=source,name=name,unit=unit,issued=t.isoformat(),original=c['issued'],start=start,target=c['target'],base=b,period=period,values=vals,window=n,delta=delta,url=url,sign=c['sign'],source_hash=c['base']['hash'] if pan else c['sha256'])
def measure(p,a):
 errors={m:abs(v-a) for m,v in p['values'].items()}
 return {'actual':a,'errors':errors,'best':[m for m,e in errors.items() if abs(e-min(errors.values()))<1e-9]}
def board(cards):
 groups=defaultdict(list)
 for c in cards:
  if 'actual' in c['result']:groups[c['key']].append(c)
 out={}
 for k,cs in groups.items():
  methods=set().union(*(c['values'] for c in cs))
  shared=[c for c in cs if methods<=c['values'].keys()]
  if not shared:continue
  mae={m:mean(c['result']['errors'][m] for c in shared) for m in sorted(methods)}
  best=[m for m,v in mae.items() if abs(v-min(mae.values()))<1e-9]
  out[k]=dict(name=cs[0]['name'],unit=cs[0]['unit'],n=len(shared),total=len(cs),mae=mae,best=best,leader=best[0] if len(shared)>=8 and len(best)==1 else None)
 return out
def replay(h):
 rows=[]
 for period,x in sorted(h.items()):
  target=offset(period,3)
  if target not in h or x['issue']>=target+'-01':continue
  for k in ['traffic','waters']:
   delta,avg,_=monthly(h,period,target,k)
   if avg is None or h[target][k] is None:continue
   p=dict(key=k,name='Транзиты' if k=='traffic' else 'Время в канале',unit='проходов/сут' if k=='traffic' else 'ч',period=period,target=target,values=forecasts(x[k],delta,avg))
   p['result']=measure(p,h[target][k]);rows.append(p)
 return rows
def cycle(d,data,t,features,history,seed=None):
 path=d/'league_log.jsonl'
 if not path.exists() and seed and seed.exists():atomic(path,seed.read_text(encoding='utf8'))
 log=load(path);plans={};results={};head='0'
 for e in log:
  if e['prev']!=head or digest({k:v for k,v in e.items() if k!='hash'})!=e['hash']:raise ValueError('Повреждён журнал сравнения')
  head=e['hash']
  (plans if e['kind']=='plan' else results)[e['id']]=e['data']
 if log and t<datetime.fromisoformat(log[-1]['at']):raise ValueError('Время раньше журнала')
 def append(kind,key,obj):
  nonlocal head
  e=dict(kind=kind,id=key,data=obj,at=t.isoformat(),prev=head)
  head=digest(e);log.append(dict(e,hash=head))
 cards=data['cards']+data['panama']['cards']
 for c in cards:
  key=c['id'];r=c['result']
  if key not in plans and r['status']=='pending':
   p=plan(c,t,features,history)
   if p:plans[key]=p;append('plan',key,p)
  if key in plans and key not in results and r['status'] in ['hit','miss','missing','cancelled']:
   p=plans[key]
   record=dict(status=r['status'],checked=t.isoformat(),receipt=r)
   if 'actual' in r:
    if t.date().isoformat()<=c['target'] or t.date().isoformat()<c.get('end',''):continue
    record.update(measure(p,r['actual']))
   results[key]=record;append('score',key,record)
 atomic(path,''.join(json.dumps(e,ensure_ascii=False)+'\n' for e in log))
 return [dict(p,result=results.get(k,dict(status='pending'))) for k,p in plans.items()],head
def publish(d,data,live=False,extra=None):
 snap=ROOT/'snapshot';t=datetime.now(timezone.utc)
 features={e['data']['sha256']:e['data'].get('features',{}) for e in load(d/'energy_log.jsonl') if e['type']=='release'}
 features.update(extra or {})
 history={r['period']:r for r in reports(load(snap/'facts.jsonl')+load(d/'facts.jsonl'),t)}
 cards,head=cycle(d,data,t,features,history,snap/'league_log.jsonl')
 hist=json.loads((snap/'replay.json').read_text(encoding='utf8'))
 summary=dict(time=t.isoformat(),cards=cards,board=board(cards),demo=board(hist),head=head,models=MODELS,health=data['health'],panama=data['panama']['as_of'],paused=data['panama']['paused'])
 atomic(d/'league.json',json.dumps(summary,ensure_ascii=False,indent=2))
 page=(ROOT/'league.html').read_text(encoding='utf8').replace('~REFRESH~','<meta http-equiv="refresh" content="120">' if live else '')
 atomic(d/'predictions_v04413.html',page.replace('~DATA~',json.dumps(summary,ensure_ascii=False).replace('<','\\u003c')))
 from balance import run as publish_balance
 publish_balance(d,summary,live)
 return summary
