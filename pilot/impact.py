"""Conditional graph traversal. No weights or probabilities inferred."""
from collections import defaultdict,deque
from calendar import monthrange
from datetime import date
import json
from pathlib import Path
from stream import atomic,sha
ROOT=Path(__file__).parent
GRAPH=json.loads((ROOT/'channels.json').read_text(encoding='utf8'))
def daily(count,period):
 d=date.fromisoformat(period[:7]+'-01')
 return count/monthrange(d.year,d.month)[1]
def walk(root,direction,edges=None,disabled=(),limit=6):
 index=defaultdict(list)
 for e in GRAPH if edges is None else edges:index[e['source']].append(e)
 todo=deque([(root,direction,[root],[])])
 out=[]
 while todo:
  node,sign,visited,ids=todo.popleft()
  if len(ids)>=limit:continue
  for e in index[node]:
   target=e['target']
   if target in visited or e['id'] in disabled:continue
   path=ids+[e['id']]
   effect=sign*e['sign']
   out.append(dict(edge=e['id'],path=path,sign=effect,target=target,depth=len(path)))
   todo.append((target,effect,visited+[target],path))
 return out

def propagate(state,disabled=()):
 roots=[];tests=[];seen=set();blocks=[]
 for x in state['queue']:
  k=x['metric'];m=state['metrics'][k]
  if not x['change'] or m['status']=='archive':continue
  if state.get('warnings') or state.get('errors') or 'сбой' in state.get('health',''):
   blocks.append(k);continue
  event=next((f for f in m['history']+m['scheduled'] if f['doc']==x['document'] and f['start']==x['start']),None)
  if not event:continue
  key=sha(json.dumps([x['scope'],k,x['document'],x['start'],x['from_value'],x['to_value']],ensure_ascii=False).encode())[:16]
  if key in seen:continue
  seen.add(key)
  r=dict(x,id=key,url=event['url'],issue=event['issue'],unit=event['unit'],name=m['label'],steps=[])
  if k=='monthly_transits':
   prev=m['previous']
   r['rates']=[round(daily(f['value'],f['period']),3) for f in (prev,event)]
   r['periods']=[prev['period'],event['period']]
  else:
   if k=='slots_day':r['template']='E0528' if x['change']>0 else 'E0527'
   r['steps']=walk(k,1 if x['change']>0 else -1,disabled=disabled)
   r['outcomes']=[]
   for target in dict.fromkeys(s['target'] for s in r['steps']):
    paths=[s for s in r['steps'] if s['target']==target]
    signs=set(s['sign'] for s in paths)
    r['outcomes'].append(dict(target=target,sign=next(iter(signs)) if len(signs)==1 else None,paths=[s['path'] for s in paths]))
   for step in r['steps']:
    e=next(e for e in GRAPH if e['id']==step['edge'])
    tests.append(dict(id=key+'-'+'.'.join(step['path']),root=key,source=x['document'],url=r['url'],scope=x['scope'],phase=x['phase'],start=x['start'],**step,indicator=e['indicator'],condition=e['condition'],counter=e['counter'],status='CONDITIONAL_REVIEW'))
  roots.append(r)
 roots.sort(key=lambda r:r['phase']!='scheduled')
 return dict(roots=roots,tests=tests,blocked=blocks)
def write_impacts(state,frames,d,live):
 result=propagate(state)
 result.update(as_of=state['as_of'],known_by=state['known_by'],graph=GRAPH)
 atomic(d/'impact.json',json.dumps(result,ensure_ascii=False,indent=2))
 atomic(d/'checks.jsonl',''.join(json.dumps(t,ensure_ascii=False)+'\n' for t in result['tests']))
 inputs=dict(frames=frames,graph=GRAPH,time=state['as_of'],cut=state['known_by'],health=state['health'])
 page=(ROOT/'impact.html').read_text(encoding='utf8').replace('~REFRESH~','<meta http-equiv="refresh" content="120">' if live else '')
 atomic(d/'predictions_v04410.html',page.replace('~DATA~',json.dumps(inputs,ensure_ascii=False).replace('<','\\u003c')))
