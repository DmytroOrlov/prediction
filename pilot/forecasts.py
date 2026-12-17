"""Prospective monthly forecasts, independent of historical scenario replay."""
from model import PAN,stamp,at
from stream import atomic,sha
from pathlib import Path
from datetime import datetime,timedelta
from calendar import monthrange
import re,json
ROOT=Path(__file__).parent
def waters(row,text):
 m=re.search(r'Canal Waters Time\s*\(hours\)\s+(\d+\.\d+)\s+(\d+\.\d+)\s+(\d+\.\d+)',text,re.I)
 if m and any(f['metric']=='monthly_transits' for f in row['facts']) and 0<float(m[3])<=float(m[1])<=float(m[2]):
  row['waters_hours']=float(m[1])
  row['waters_evidence']=m[0]
def next_month(day):
 return (day.replace(day=28)+timedelta(days=4)).replace(day=1)
def reports(rows,t):
 for r in rows:
  if r['source']!='ACP' or not r.get('issue') or not r.get('available_at'):continue
  if stamp(r.get('known_at',r['available_at']))>t or at(r['issue'])>t:continue
  for f in r['facts']:
   if f['metric']!='monthly_transits':continue
   p=f['period'];n=monthrange(*map(int,p.split('-')))[1]
   if at(p+'-01').date()+timedelta(days=n)>at(r['issue']).date():continue
   yield dict(period=p,traffic=f['value']/n,waters=r.get('waters_hours'),count=f['value'],days=n,
              url=r['url'],issue=r['issue'],doc=r['document_id'],hash=r['content_sha256'],received=r.get('known_at',r['available_at']))
def proposals(state,obs,t):
 today=t.astimezone(PAN).date()
 target=next_month(today)
 start=target.isoformat()
 if not obs:return
 base=max(obs,key=lambda x:(x['period'],x['issue'],x['received']))
 if (target-at(base['period']+'-01').date()).days>100:return
 for k,metric in [('slots_day','traffic'),('draft_m','waters')]:
  series=state['metrics'][k]
  candidates=[f for f in series['history']+series['scheduled'] if f['start']<=start]
  if not candidates or base[metric] is None:continue
  driver=candidates[-1]
  if driver['start'][:7]<=base['period']:continue
  if any(f['start'][:7]==start[:7] and f['start']>start for f in series['scheduled']):continue
  if metric=='traffic':
   point=driver['value'];delta=point-base[metric];route='slots_day → traffic'
  else:
   if len(candidates)<2:continue
   point=None;delta=candidates[-2]['value']-driver['value'];route='P1 → P2 → P3 → P5 → Canal Waters Time'
  if not delta:continue
  yield dict(id='ACP-'+start[:7]+'-'+metric,version='4.4.11',metric=metric,issued=t.isoformat(),target=start[:7],start=start,
   end=next_month(target).isoformat(),deadline=(next_month(target)+timedelta(days=60)).isoformat(),
   base=base,point=point,sign=1 if delta>0 else -1,driver=k,level=driver['value'],driver_start=driver['start'],
   source=driver['url'],document=driver['doc'],path=route,rule='strict_direction_v1',cancel='driver_replaced_before_start',
   previous_level=candidates[-2]['value'] if len(candidates)>1 else None)
def outcome(p,state,obs,t):
 start=at(p['start']);k=p['metric'];series=state['metrics'][p['driver']]
 if t<start:
  seq=[f for f in series['history']+series['scheduled'] if f['start']<=p['start']]
  if seq and seq[-1]['value']!=p['level']:
   return dict(status='cancelled',reason='До начала месяца изменился исходный лимит',source=seq[-1]['url'])
  return
 if t<at(p['end']):return
 valid=[x for x in obs if x['period']==p['target'] and x[k] is not None and
        stamp(x['received'])>=at(p['end']) and stamp(x['received'])<at(p['deadline']) and at(x['issue'])>=at(p['end'])]
 if not valid:
  if t>=at(p['deadline']):return dict(status='missing',reason='Нет отчёта в установленный срок')
  return
 a=min(valid,key=lambda x:(x['received'],x['doc']))
 actual=a[k];control=p['base'][k];hit=(actual-control)*p['sign']>0
 ev=dict(status='hit' if hit else 'miss',actual=actual,report=a,control=control)
 if p['point'] is not None:
  ev.update(error=abs(actual-p['point']),control_error=abs(actual-control))
 return ev
def digest(event):
 return sha(json.dumps(event,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode())
def update(d,state,rows,t,live=False,initial=None):
 path=d/'forecast_log.jsonl'
 if not path.exists() and initial and initial.exists() and initial.resolve()!=path.resolve():
  atomic(path,initial.read_text(encoding='utf8'))
 events=[];last='0';plans={};results={}
 for line in path.read_text(encoding='utf8').splitlines() if path.exists() else []:
  e=json.loads(line);h=e.pop('hash')
  if digest(e)!=h or e['prev']!=last:raise ValueError('Нарушена цепочка журнала')
  last=h;events.append(dict(e,hash=h))
  (plans if e['type']=='issue' else results)[e['id']]=e['data']
 if events and t<stamp(events[-1]['at']):raise ValueError('Для прошлого используйте отдельную папку')
 def append(kind,key,data):
  nonlocal last
  e=dict(type=kind,id=key,at=t.isoformat(),data=data,prev=last)
  last=digest(e);events.append(dict(e,hash=last))
 obs=list(reports(rows,t))
 paused=bool(state.get('errors') or state.get('warnings') or 'сбой' in state.get('health',''))
 if not paused:
  for key,p in plans.items():
   if key not in results:
    verdict=outcome(p,state,obs,t)
    if verdict:
     verdict['checked']=t.isoformat();results[key]=verdict;append('resolve',key,verdict)
  for p in proposals(state,obs,t):
   if p['id'] not in plans:
    plans[p['id']]=p;append('issue',p['id'],p)
 atomic(path,''.join(json.dumps(e,ensure_ascii=False)+'\n' for e in events))
 cards=[]
 for key,p in plans.items():
  status='pending' if t<at(p['start']) else 'running' if t<at(p['end']) else 'waiting'
  cards.append(dict(p,result=results.get(key,dict(status=status))))
 scores={}
 for m in ['traffic','waters']:
  done=[p['result'] for p in cards if p['metric']==m and p['result']['status'] in ['hit','miss']]
  n=len(done);hits=sum(x['status']=='hit' for x in done)
  scores[m]=dict(scored=n,hits=hits,accuracy=hits/n if n else None)
  if n and m=='traffic':
   for k in ['error','control_error']:scores[m][k]=sum(x[k] for x in done)/n
 data=dict(as_of=t.isoformat(),paused=paused,cards=cards[::-1],scores=scores,hash=last)
 atomic(d/'forecasts.json',json.dumps(data,ensure_ascii=False,indent=2))
 html=(ROOT/'forecast.html').read_text(encoding='utf8').replace('~REFRESH~','<meta http-equiv="refresh" content="120">' if live else '')
 atomic(d/'predictions_v04411.html',html.replace('~DATA~',json.dumps(data,ensure_ascii=False).replace('<','\\u003c')))
 return data
