"""State reconstructed from publication dates, with an independent knowledge clock."""
from datetime import datetime,timezone,timedelta
from pathlib import Path
import json,sqlite3
from stream import atomic,now,sha
from extract import labels
ROOT=Path(__file__).parent
PAN=timezone(timedelta(hours=-5))
# Reviewed amendments, applicable only to the exact source bytes.
EDITS={
'f21961f5913b24b82a13b5ab70a31e0dacae91d7c2fff26dfca533ba92c97404':
 [('2026-08-26',14.63,'2026-09-02'),('2026-09-03',14.48,'2026-10-01')],
'30d2225fe56f21c021413e6c8d84b47138695702521732e6717960a9d3c0794b':
 [('2026-10-01',14.48,None)]}
def stamp(s):
 t=datetime.fromisoformat(s.replace('Z','+00:00'))
 if not t.tzinfo:raise ValueError('Укажите часовой пояс')
 return t
def at(s):
 return datetime.fromisoformat(s).replace(tzinfo=PAN) if len(s)==10 else stamp(s)
def ledger(d,rows,cut):
 """Version facts independently from the URL index. Ignore transient fetch failures."""
 db=sqlite3.connect(d/'versions.sqlite')
 with db:
  db.execute('create table if not exists log(seq integer primary key,id text,seen text,sig text,body text)')
  for r in rows:
   if r['state']=='error':continue
   key=r['document_id']
   sig=sha(json.dumps([r.get(k) for k in ('revision','content_sha256','issue','facts','state')],sort_keys=True).encode())
   old=db.execute('select sig from log where id=? order by seq desc limit 1',(key,)).fetchone()
   if old and old[0]==sig:continue
   seen=now() if old else r['available_at']
   db.execute('insert into log values(NULL,?,?,?,?)',(key,seen,sig,json.dumps(r)))
 latest={}
 for k,t,b in db.execute('select id,seen,body from log order by seq'):
  if stamp(t)<=cut:latest[k]=dict(json.loads(b),known_at=t)
 db.close()
 return list(latest.values())
def build(rows,t):
 day=t.astimezone(PAN).date().isoformat()
 series={k:[] for k in labels}
 changes=[];warnings=[]
 for r in sorted(rows,key=lambda x:(x.get('issue') or '',x['document_id'])):
  if not r.get('issue') or r['issue']>day:continue
  info=dict(doc=r['document_id'],url=r['url'],issue=r['issue'],scope=r['scope'])
  if r['state']=='postponed':
   edits=EDITS.get(r['content_sha256'],[])
   if not edits:warnings.append(info['doc']+' · срок требует сверки')
   for old,val,new in edits:
    found=[f for f in series['draft_m'] if f['start']==old and f['value']==val]
    if not found:warnings.append(info['doc']+' · отсутствует исходный лимит')
    for f in found:
     series['draft_m'].remove(f)
     changes.append(dict(**info,old=old,new=new,value=val))
     if new:series['draft_m'].append(dict(f,start=new,amendment=info))
  for f in r['facts']:
   k=f['metric']
   if k not in series:continue
   start=f['effective'] or f['period']
   if not start:
    warnings.append(info['doc']+' · неизвестна дата');continue
   if len(start)==7:start+='-01'
   if f['kind']=='retained':
    prior=[p for p in series[k] if p['start']<=start]
    if prior and max(prior,key=lambda p:p['start'])['value']==f['value']:continue
   series[k].append(dict(f,**info,start=start))
 metrics={};queue=[]
 for k,events in series.items():
  values={}
  for f in events:
   old=values.get(f['start'])
   if old and old['issue']==f['issue'] and old['value']!=f['value']:warnings.append(k+' · конфликт значений')
   values[f['start']]=f
  seq=sorted(values.values(),key=lambda f:at(f['start']))
  history=[];future=[];expired=[]
  for f in seq:
   if at(f['start'])>t:future.append(f)
   elif f['end'] and at(f['end'])<=t:expired.append(f)
   else:history.append(f)
  last=history[-1] if history else None
  prev=history[-2] if len(history)>1 else None
  def delta(a,b):return round(a['value']-b['value'],5) if a and b else None
  status='active' if last else 'ended' if expired else 'unknown'
  if last and last['kind'] in ('observed','estimate'):
   status='observation'
   if last['kind']=='estimate' and (t.astimezone(PAN).date()-at(last['start']).date()).days>1:status='archive'
  metrics[k]=dict(label=labels[k][0],status=status,current=last,previous=prev,delta=delta(last,prev),history=history,expired=expired,scheduled=future)
  for event,base,mode in [(last,prev,status)]+[(f,future[i-1] if i else last,'scheduled') for i,f in enumerate(future)]:
   diff=delta(event,base)
   if not diff or mode=='archive':continue
   queue.append(dict(metric=k,scope=event['scope'],document=event['doc'],channel=event['channel'],change=diff,from_value=base['value'],to_value=event['value'],start=event['start'],phase=mode,template=event.get('candidate'),status='REVIEW_REQUIRED'))
 return dict(as_of=t.isoformat(),metrics=metrics,amendments=changes,warnings=warnings,queue=queue)
def publish(rows,d,t,live=False,health='Снимок',cut=None):
 from impact import propagate,write_impacts
 cut=cut or t
 known=ledger(d,rows,cut)
 state=build(known,t)
 state.update(known_by=cut.isoformat(),health=health,documents=len(known),errors=[r['document_id'] for r in rows if r['state']=='error'])
 atomic(d/'world.json',json.dumps(state,ensure_ascii=False,indent=2))
 atomic(d/'hypotheses.jsonl',''.join(json.dumps(q,ensure_ascii=False)+'\n' for q in state['queue']))
 days={t.astimezone(PAN).date().isoformat()}
 for r in known:
  if r.get('issue'):days.add(r['issue'])
  for f in r['facts']:
   for x in (f['effective'],f['end']):
    if x:days.add(x[:10])
   if f['kind']=='estimate' and f['period']:days.add((at(f['period'])+timedelta(days=2)).date().isoformat())
 for edits in (EDITS.get(r.get('content_sha256'),[]) for r in known):
  for old,v,new in edits:days.update([old,new or old])
 today=t.astimezone(PAN).date().isoformat()
 frames={};impacts={}
 for day in sorted(days):
  view=state if day==today else build(known,at(day)+timedelta(hours=23,minutes=59,seconds=59))
  outcome=propagate(dict(view,health=health,errors=state["errors"]))
  impacts[day]=dict(roots=outcome["roots"],blocked=outcome["blocked"],warnings=view["warnings"])
  frames[day]=dict(m={k:{'s':v['status'],'h':[[f['period'] or f['start'],f['value'],f['url'],f['issue'],f['end']] for f in v['history']+v['expired']],'next':[[f['start'],f['value'],f['url']] for f in v['scheduled']]} for k,v in view['metrics'].items()},a=view['amendments'],w=view['warnings'])
 data=dict(queue=state['queue'],frames=frames,today=today,labels=labels,health=health,errors=len(state['errors']),cut=cut.astimezone(timezone.utc).isoformat(),time=t.astimezone(timezone.utc).isoformat())
 html=(ROOT/'world.html').read_text(encoding='utf8').replace('~REFRESH~','<meta http-equiv="refresh" content="120">' if live else '').replace('~DATA~',json.dumps(data,ensure_ascii=False).replace('<','\\u003c'))
 atomic(d/'predictions_v0449.html',html)
 write_impacts(state,dict(today=today,days=impacts),d,live)
 return state
if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser()
 p.add_argument('--at',default='2026-12-17T08:45:00+00:00')
 p.add_argument('--known-by')
 p.add_argument('--dir',type=Path,default=ROOT/'snapshot')
 a=p.parse_args()
 rows=list(map(json.loads,(a.dir/'facts.jsonl').read_text(encoding='utf8').splitlines()))
 t=stamp(a.at)
 s=publish(rows,a.dir,t,cut=stamp(a.known_by) if a.known_by else t)
 print(s['documents'],len(s['queue']),s['warnings'])
