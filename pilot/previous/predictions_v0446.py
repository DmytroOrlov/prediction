"""Reconstructed holdout evaluation. Python 3.9+, offline."""
import json, calendar, statistics, hashlib
from pathlib import Path
from datetime import date,timedelta
ROOT=Path(__file__).resolve().parent
def read():return json.loads((ROOT/'data.json').read_text())
def days(m):return calendar.monthrange(*map(int,m.split('-')))[1]
def available(x):return date.fromisoformat(x['issue'])+timedelta(days=1)
def rate(x,k):return x[k]/days(x['month'])
def unique(rows):
 if len(rows)!=1:raise ValueError('Missing or ambiguous record')
 return rows[0]
def train(d):
 t=[unique([x for x in d['traffic'] if x['month']==m]) for m in ['2023-12']+['2024-0'+str(i) for i in range(1,6)]]
 if any(available(x)>date(2024,7,1) for x in t):raise ValueError('Training release late')
 ida=[unique([x for x in d['oil'] if x['date']==s and x['storm']=='Ida']) for s in ('2021-08-29','2021-08-30')]
 return dict(offset=statistics.mean(rate(x,'total')-x['pilot'] for x in t),share=sum(x['neo'] for x in t)/sum(x['total'] for x in t),delta=ida[1]['percent']-ida[0]['percent'])
def freeze(d):
 p=train(d);rows=[]
 for i in range(7,11):
  m=f'2024-{i:02}';cut=date.fromisoformat(m+'-01')
  candidates=[x for x in d['traffic'] if x['month']<m and available(x)<=cut]
  last=max(x['month'] for x in candidates);base=unique([x for x in candidates if x['month']==last])
  schedule=[]
  for j in range(days(m)):
   t=str(cut+timedelta(days=j))
   a=[x for x in d['slots'] if available(x)<=cut and x['start']<=t<=x['end']]
   if not a:raise ValueError('Uncovered '+t)
   source=unique([x for x in a if x['issue']==max(y['issue'] for y in a)])
   schedule.append([t,source['count'],source['issue']])
  raw=statistics.mean(x[1] for x in schedule)
  rows.append(dict(key=m,baseline_month=last,base=rate(base,'total'),neo_base=rate(base,'neo'),raw=raw,adjusted=raw+p['offset'],neo=raw*p['share'],schedule=schedule))
 storms=[]
 for name,t in [('Francine','2024-09-11'),('Helene','2024-09-26')]:
  a=unique([x for x in d['oil'] if x['storm']==name and x['date']==t])
  storms.append(dict(key=name,issue=t,next_date=str(date.fromisoformat(t)+timedelta(days=1)),base=a['percent'],adjusted=max(0,min(100,a['percent']+p['delta']))))
 out=dict(version='4.4.6',mode='retrospective',fit=p,canal=rows,oil=storms,protocol=hashlib.sha256((ROOT/'protocol.txt').read_bytes()).hexdigest())
 return dict(payload=out,sha256=checksum(out))
def checksum(x):return hashlib.sha256(json.dumps(x,sort_keys=True,allow_nan=False).encode()).hexdigest()
def score(f,d,asof='2024-11-15'):
 b=f['payload'];cut=date.fromisoformat(asof)
 if checksum(b)!=f['sha256']:raise ValueError('Digest mismatch')
 groups={'total':[],'neo':[],'oil':[]}
 def add(g,k,a,**pred):
  groups[g].append(dict(key=k,actual=a,forecast=pred,errors={name:abs(v-a) for name,v in pred.items()}))
 for r in b['canal']:
  a=[x for x in d['traffic'] if x['month']==r['key'] and available(x)<=cut]
  if not a:continue
  x=unique(a)
  if date.fromisoformat(x['issue'])<=date.fromisoformat(x['month']+'-01')+timedelta(days=days(x['month'])-1):raise ValueError('Premature report')
  add('total',r['key'],rate(x,'total'),base=r['base'],raw=r['raw'],adjusted=r['adjusted'])
  add('neo',r['key'],rate(x,'neo'),base=r['neo_base'],adjusted=r['neo'])
 for r in b['oil']:
  a=[x for x in d['oil'] if x['storm']==r['key'] and x['date']==r['next_date'] and x['date']<=asof]
  if a:add('oil',r['key'],unique(a)['percent'],base=r['base'],adjusted=r['adjusted'])
 return dict(asof=asof,sha256=f['sha256'],groups=groups,mae={g:{k:statistics.mean(x['errors'][k] for x in a) for k in a[0]['errors']} if a else None for g,a in groups.items()})
if __name__=='__main__':
 import argparse
 q=argparse.ArgumentParser();q.add_argument('action',choices=['freeze','score','run']);q.add_argument('--snapshot',type=Path);q.add_argument('--as-of',default='2024-11-15');a=q.parse_args()
 data=read()
 if a.action=='score' and not a.snapshot:q.error('provide --snapshot')
 f=json.loads(a.snapshot.read_text()) if a.action=='score' else freeze(data)
 print(json.dumps(f if a.action=='freeze' else score(f,data,a.as_of),indent=2,allow_nan=False))
