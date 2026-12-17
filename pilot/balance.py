"""Prospective oil-balance challenger. All volumes in thousand barrels."""
import csv,io,json,math,hashlib
from datetime import date,datetime,timedelta,timezone
from pathlib import Path
from statistics import mean
from stream import atomic
ROOT=Path(__file__).resolve().parent
FIRST=date(2026,12,25)
LAST=FIRST+timedelta(weeks=51)
DECISION=LAST+timedelta(days=28)
STOCK='WCESTUS1'
NET='WCESCUS2'
# series: name, accounting sign, chosen weekly statistic
TERMS={'WCRFPUS2':('Добыча',1,'Weekly'),'WCRIMUS2':('Импорт',1,'4-Week'),
 'WCREXUS2':('Экспорт',-1,'4-Week'),'WCRRIUS2':('Подача на НПЗ',-1,'Weekly'),
 'W_EPC0_TVP_NUS_MBBLD':('Переводы в сырую нефть',1,'4-Week'),
 'WCRAUUS2':('Статистическая поправка',1,'4-Week'),'WCSSCUS2':('Изменение стратегического резерва',-1,'4-Week')}
NAMES={'balance':'Нефтяной баланс','hold':'Последнее значение','trend':'Продолжение изменения','mean':'Средний уровень','pilot':'Правило пилота','net':'Среднее изменение запасов'}
POLICY=dict(version='4.4.14',first=str(FIRST),last=str(LAST),decision=str(DECISION),weeks=52,horizon=14,min_pairs=47,min_block=11,min_wins=3,min_gain=.10,terms=TERMS,methods=NAMES)
def digest(x):return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
def inputs(text):
 vals={};dates=set()
 for r in csv.DictReader(io.StringIO(text)):
  k=r['Sourcekey'];f=r['Frequency']
  if k not in [*TERMS,NET,STOCK] or f not in ('Weekly','4-Week'):continue
  if r['Units']!=('thousand barrels' if k==STOCK else 'thousand barrels per day') or r['Suppression_Flag'].strip():raise ValueError('Единицы или пропуск')
  dates.add((r['Date'],r['Release_Date']))
  v=float(r['Value'])
  if not math.isfinite(v) or f in vals.setdefault(k,{}):raise ValueError('Повтор или пропуск')
  vals[k][f]=v
 if len(dates)!=1:raise ValueError('Дата')
 for f in ('Weekly','4-Week'):
  x=sum(s*vals[k][f] for k,(_,s,_) in TERMS.items())
  if abs(x-vals[NET][f])>4:raise ValueError('Нарушение баланса')
 return vals
def proposal(c,v,t):
 if c['key']!=STOCK or c['result']['status']!='pending' or not v:return
 target=date.fromisoformat(c['target'])
 if (target-date.fromisoformat(c['period'])).days!=14 or t.date()>=target-timedelta(days=6) or datetime.fromisoformat(c['issued'])>t:return
 if c['base']!=v[STOCK]['Weekly']:return
 parts={k:s*v[k][f] for k,(_,s,f) in TERMS.items()}
 values=dict(c['values'],balance=c['base']+14*sum(parts.values()),net=c['base']+14*v[NET]['4-Week'])
 if set(values)!=set(NAMES) or min(values.values())<0:return
 return dict(id=c['id'],issued=t.isoformat(),target=c['target'],period=c['period'],base=c['base'],values=values,parts=parts,inputs=v,source_hash=c['source_hash'],url=c['url'],protocol=digest(POLICY))
def evaluate(cards,today):
 matched={}
 for c in cards:
  d=date.fromisoformat(c['target'])
  if FIRST<=d<=LAST and d.weekday()==4 and 'actual' in c['result'] and set(c['values'])==set(NAMES):
   matched[d]={k:abs(x-c['result']['actual']) for k,x in c['values'].items()}
 def scores(rows):return {k:mean(r[k] for r in rows) for k in NAMES} if rows else {}
 full=scores(list(matched.values()));blocks=[]
 for i in range(4):
  subset=[v for d,v in matched.items() if (d-FIRST).days//91==i]
  s=scores(subset)
  blocks.append(dict(n=len(subset),mae=s,win=len(subset)>=11 and s['balance']<min(v for k,v in s.items() if k!='balance')))
 best=min((k for k in full if k!='balance'),key=full.get,default=None)
 gain=1-full['balance']/full[best] if best and full[best]>0 else None
 ok=len(matched)>=47 and all(x['n']>=11 for x in blocks)
 status='collecting' if today<DECISION else 'insufficient' if not ok else 'pass' if gain is not None and gain>=.1-1e-12 and sum(x['win'] for x in blocks)>=3 else 'fail'
 return dict(n=len(matched),mae=full,blocks=blocks,best=best,gain=gain,status=status)
def run(d,summary,live=False):
 t=datetime.fromisoformat(summary['time']).astimezone(timezone.utc)
 snap=ROOT/'snapshot';path=d/'balance_log.jsonl'
 if not path.exists() and (snap/path.name).exists():atomic(path,(snap/path.name).read_text(encoding='utf8'))
 def rows(p):return list(map(json.loads,p.read_text(encoding='utf8').splitlines())) if p.exists() else []
 sources=json.loads((snap/'balance_inputs.json').read_text(encoding='utf8'))
 for e in rows(d/'energy_log.jsonl'):
  if e['type']=='release' and e['data'].get('balance'):sources[e['data']['sha256']]=e['data']['balance']
 log=rows(path);head='0';plans={};closed={}
 for e in log:
  if e['prev']!=head or digest({k:v for k,v in e.items() if k!='hash'})!=e['hash']:raise ValueError('Журнал баланса повреждён')
  head=e['hash'];x=e['data']
  if e['type']=='issue' and x['protocol']!=digest(POLICY):raise ValueError('Изменились правила')
  (plans if e['type']=='issue' else closed)[x['id']]=x
 def append(kind,x):
  nonlocal head
  e=dict(type=kind,prev=head,time=t.isoformat(),data=x)
  head=digest(e);log.append(dict(e,hash=head))
 for c in summary['cards']:
  if c['key']!=STOCK:continue
  key=c['id'];r=c['result']
  if key not in plans:
   p=proposal(c,sources.get(c['source_hash']),t)
   if p:plans[key]=p;append('issue',p)
  if key in plans and key not in closed and r['status']!='pending':
   z=dict(id=key,status=r['status'])
   if 'actual' in r:
    if t.date().isoformat()<=c['target']:continue
    z.update(actual=r['actual'],receipt=r['receipt'],errors={k:abs(v-r['actual']) for k,v in plans[key]['values'].items()})
    z['status']='scored'
   closed[key]=z;append('result',z)
 atomic(path,''.join(json.dumps(e,ensure_ascii=False)+'\n' for e in log))
 cards=[dict(p,result=closed.get(k,dict(status='pending'))) for k,p in plans.items()]
 data=dict(cards=cards[::-1],policy=POLICY,metrics=evaluate(cards,t.date()),time=t.isoformat(),health=summary['health']['stocks'],head=head)
 atomic(d/'balance.json',json.dumps(data,ensure_ascii=False,indent=2))
 page=(ROOT/'balance.html').read_text(encoding='utf8').replace('~REFRESH~','<meta http-equiv="refresh" content="120">' if live else '')
 atomic(d/'predictions_v04414.html',page.replace('~DATA~',json.dumps(data,ensure_ascii=False).replace('<','\\u003c')))
 return data
