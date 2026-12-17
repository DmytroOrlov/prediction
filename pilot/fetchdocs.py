from urllib.parse import quote
from stream import *
import subprocess,concurrent.futures
def download(x):
 url=x['url']
 if not valid(x['source'],url):raise ValueError('domain')
 with urlopen(Request(quote(url,safe=':/?%&=+'),headers={'User-Agent':'Predictions/0.4.4.8'}),timeout=15) as f:
  if not valid(x['source'],f.url):raise ValueError('redirect')
  b=f.read(12500001)
 if len(b)>12500000:raise ValueError('size')
 return b
def path(d,x):return d/(sha(x['url'].encode())+'.bin')
def batch(rows,d):
 d.mkdir(exist_ok=True,parents=True)
 def get(x):
  p=path(d,x)
  if p.exists():return
  try:
   b=download(x);tmp=p.with_suffix('.part');tmp.write_bytes(b);tmp.replace(p)
  except Exception as e:print(x['document_id'],str(e),flush=True)
 with concurrent.futures.ThreadPoolExecutor(4) as pool:list(pool.map(get,rows))
if __name__=='__main__':batch(list(map(json.loads,open('snapshot/events.jsonl'))),Path('cache'))
