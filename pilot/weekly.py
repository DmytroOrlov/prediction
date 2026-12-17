"""EIA weekly pilot. Independent source failures, fixed targets, first observation scoring."""
import csv,io,json,math,sys,hashlib
from datetime import datetime,date,timedelta,timezone
from urllib.request import urlopen,Request
from pathlib import Path
from stream import atomic
ROOT=Path(__file__).resolve().parent
URL={'stocks':'https://ir.eia.gov/wpsr/psw01.2.csv','flow':'https://ir.eia.gov/wpsr/psw02.2.csv','gas':'https://ir.eia.gov/ngs/wngsr.json'}
names={'stocks':dict(zip('WCESTUS1 WGTSTUS1 WDISTUS1 WKJSTUS1 WRESTUS1 W_EPOOXE_SAE_NUS_MBBL'.split(),['Нефть без стратегического резерва','Бензин','Дистилляты','Авиакеросин','Остаточное топливо','Топливный этанол'])),
'flow':dict(zip('WCRFPUS2 WCRRIUS2 WCRIMUS2 WCREXUS2 WGFUPUS2 WDIUPUS2 WKJUPUS2 WRPUPUS2'.split(),['Добыча нефти','Подача нефти на НПЗ','Импорт нефти','Экспорт нефти','Поставки бензина','Поставки дистиллятов','Поставки авиакеросина','Поставки нефтепродуктов всего'])),
'gas':{'png.nw2_epg0_swo_r'+k+'_bcf.w':v for k,v in zip(['48','31','32','33','34','35'],['48 смежных штатов','Восток','Средний Запад','Южный центр','Горный регион','Тихоокеанский регион'])}}
units={'stocks':'тыс. барр.','flow':'тыс. барр./сут','gas':'млрд куб. футов'}
day=date.fromisoformat
def parse(src,b):
 text=b.decode('utf-8-sig')
 data={};features={}
 if src=='gas':
  obj=json.loads(text)
  y,m,d=obj['release_date'][:11].split('-')
  release=date(int(y),'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split().index(m)+1,int(d))
  period=day(obj['current_week'])
  for item in obj['series']:
   k=item['series_id']
   if k not in names[src] or item['unitsshort']!='bcf':continue
   v=dict(item['data']);last=float(v[str(period)])
   data[k]=(last,last-float(v[str(period-timedelta(days=7))]))
 else:
  group={};dates=set()
  for row in csv.DictReader(io.StringIO(text)):
   k=row['Sourcekey'];f=row['Frequency']
   if k not in names[src] or f not in ('Weekly','4-Week','Change from Prior Week'):continue
   if row['Suppression_Flag'].strip() or row['Units']!=('thousand barrels' if src=='stocks' else 'thousand barrels per day'):continue
   dates.add((row['Date'],row['Release_Date']))
   if f in group.setdefault(k,{}):raise ValueError('Повтор значения')
   group[k][f]=float(row['Value'])
  if len(dates)!=1:raise ValueError('Нет единой даты отчёта')
  period,release=map(day,dates.pop())
  for k,x in group.items():
   v=x['Weekly']
   if 'Change from Prior Week' in x and '4-Week' in x:
    features[k]=[x['Change from Prior Week'],x['4-Week']]
   data[k]=(v,x['Change from Prior Week'] if src=='stocks' else x['4-Week']-v)
 if set(data)!=set(names[src]) or period.weekday()!=4 or release<=period:raise ValueError('Неполная таблица или дата')
 if not all(math.isfinite(v) and v>=0 and math.isfinite(diff) for v,diff in data.values()):raise ValueError('Значения вне диапазона')
 balance=None
 if src=='stocks':
  from balance import inputs
  try:balance=inputs(text)
  except (ValueError,KeyError):pass
 return dict(balance=balance,features=features,src=src,period=str(period),release=str(release),data=data,sha256=hashlib.sha256(b).hexdigest())
def download(src):
 with urlopen(Request(URL[src],headers={'User-Agent':'Predictions/4.4.12'}),timeout=15) as f:
  b=f.read(2000001)
 if len(b)>2000000:raise ValueError('Слишком большой файл')
 return parse(src,b)
def digest(e):return hashlib.sha256(json.dumps(e,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def cycle(folder,now,feed,seed=None):
 path=folder/'energy_log.jsonl'
 if not path.exists() and seed and seed.exists():atomic(path,seed.read_text(encoding='utf8'))
 events=[];plans={};results={};seen=set();latest={};head='0'
 def apply(e):
  nonlocal head
  if e['prev']!=head or digest({k:v for k,v in e.items() if k!='hash'})!=e['hash']:raise ValueError('Журнал повреждён')
  head=e['hash'];events.append(e);p=e['data']
  if e['type']=='issue':
   plans[p['id']]=p;seen.add((p['key'],p['base_week']))
  elif e['type']=='result':results[p['id']]=p
  else:latest[p['src']]=p
 def add(kind,obj):
  e=dict(type=kind,data=obj,time=now.isoformat(),prev=head);apply(dict(e,hash=digest(e)))
 if path.exists():
  for line in path.read_text(encoding='utf8').splitlines():apply(json.loads(line))
 if events and datetime.fromisoformat(events[-1]['time'])>now:raise ValueError('Проверьте системное время')
 today=now.astimezone(timezone.utc).date()
 target=today+timedelta(days=(4-today.weekday())%7+7)
 health={}
 for src in URL:
  try:
   obj=feed(src);p=day(obj['period']);release=day(obj['release'])
   if release>today or src in latest and p<day(latest[src]['period']):raise ValueError('Дата вне очереди')
  except Exception as exc:
   health[src]='Сбой · '+type(exc).__name__;continue
  if src not in latest or obj['sha256']!=latest[src]['sha256']:add('release',obj)
  age=(today-release).days
  health[src]='Выпуск '+str(release)+(' · устарел' if age>7 else '')
  for k,(v,diff) in obj['data'].items():
   key=k+'@'+str(p)
   if key in plans and key not in results and today<day(plans[key]['deadline']):
    a=plans[key];direction=(v>a['base'])-(v<a['base'])
    add('result',dict(id=key,status='hit' if direction==a['sign'] else 'miss',actual=v,checked=str(today),release=str(release),sha256=obj['sha256'],error=abs(v-a['point']),control_error=abs(v-a['base'])))
   key=k+'@'+str(target)
   if age>7 or (today-p).days>13 or key in plans or (k,str(p)) in seen:continue
   point=v+diff/2
   if point<0:continue
   add('issue',dict(id=key,key=k,src=src,name=names[src][k],unit=units[src],url=URL[src],base=v,base_week=str(p),release=str(release),issued=now.isoformat(),target=str(target),deadline=str(target+timedelta(days=28)),sha256=obj['sha256'],point=point,sign=(diff>0)-(diff<0),factor=diff,rule='half_reversion' if src=='flow' else 'half_momentum'))
 for key,a in plans.items():
  if key not in results and today>=day(a['deadline']):add('result',dict(id=key,status='missing',checked=str(today)))
 atomic(path,''.join(json.dumps(e,ensure_ascii=False)+'\n' for e in events))
 cards=[dict(a,result=results.get(k,dict(status='pending'))) for k,a in plans.items()]
 stats={}
 for c in cards:
  z=stats.setdefault(c['key'],dict(n=0,hits=0,mae=None,control_mae=None))
  r=c['result']
  if 'actual' in r:
   n=z['n'];z.update(n=n+1,hits=z['hits']+int(r['status']=='hit'),mae=((z['mae'] or 0)*n+r['error'])/(n+1),control_mae=((z['control_mae'] or 0)*n+r['control_error'])/(n+1))
 return dict(cards=cards,stats=stats,health=health,head=head,time=now.isoformat())
def run(folder,live=False,feed=download):
 data=cycle(folder,datetime.now(timezone.utc),feed,ROOT/'snapshot/energy_log.jsonl')
 pan=folder/'forecasts.json'
 data['panama']=json.loads((pan if pan.exists() else ROOT/'snapshot/forecasts.json').read_text(encoding='utf8'))
 atomic(folder/'portfolio.json',json.dumps(data,ensure_ascii=False,indent=2))
 html=(ROOT/'portfolio.html').read_text(encoding='utf8').replace('~REFRESH~','<meta http-equiv="refresh" content="120">' if live else '')
 atomic(folder/'predictions_v04412.html',html.replace('~DATA~',json.dumps(data,ensure_ascii=False).replace('<','\\u003c')))
 from league import publish
 publish(folder,data,live)
 print(data['health'],len(data['cards']),flush=True)
 return data

if __name__=='__main__':
 import webbrowser
 d=ROOT/'state';d.mkdir(exist_ok=True)
 data=run(d)
 if '--no-open' not in sys.argv:webbrowser.open((d/'predictions_v04414.html').as_uri())
 sys.exit(int(any(v.startswith('Сбой') for v in data['health'].values())))
