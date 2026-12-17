"""Predictions 4.4.7. Standard library only, Python 3.9+."""
import argparse,sqlite3,json,hashlib,time,re,os,sys,webbrowser
from pathlib import Path
from datetime import datetime,timezone
from html.parser import HTMLParser
from html import escape
from urllib.parse import urljoin,urlsplit,urldefrag
from urllib.request import Request,urlopen
ROOT=Path(__file__).resolve().parent
URL={'ACP':'https://pancanal.com/en/maritime-services/advisory-to-shipping/','BSEE':'https://www.bsee.gov/resources-tools/planning-preparedness/hurricane/hurricane-history'}
def now():return datetime.now(timezone.utc).isoformat(timespec='microseconds')
def sha(b):return hashlib.sha256(b).hexdigest()
def valid(src,url):
 p=urlsplit(url)
 return p.scheme=='https' and p.netloc in (urlsplit(URL[src]).netloc,urlsplit(URL[src]).netloc.removeprefix('www.'),'www.pancanal.com' if src=='ACP' else 'www.bsee.gov')
def key(x):
 if x['source']=='ACP':
  m=re.search(r'\bA\s*[-–—]\s*(\d{1,3})\s*[-–—]\s*(20\d\d|\d\d)\b',x['title'],re.I)
  if not m:return None
  return 'ACP:%04d:%03d'%(2000+int(m[2][-2:]),int(m[1]))
 return 'BSEE:'+urlsplit(x['url']).path.rstrip('/')
class Index(HTMLParser):
 def __init__(self,src):
  super().__init__();self.src=src;self.links=[];self.href=None;self.buf=[];self.context=''
 def handle_starttag(self,t,attrs):
  if t=='li':self.context=''
  if t=='a':self.href=dict(attrs).get('href');self.buf=[]
 def handle_data(self,s):
  if self.href:self.buf.append(s)
  else:self.context=(self.context+s)[-100:]
 def handle_endtag(self,t):
  if t!='a' or not self.href:return
  href=self.href;self.href=None
  url=urldefrag(urljoin(URL[self.src],href))[0]
  title=' '.join(' '.join(self.buf).split())
  if not valid(self.src,url) or not title:return
  x=dict(source=self.src,url=url,title=title,issue=None)
  if self.src=='ACP':
   if not key(x) or int(key(x).split(':')[1])<2026:return
  else:
   if not re.search(r'(BSEE|MMA).*Monitors.*Gulf|Hurricane .*Activity Statistics',title,re.I):return
   m=re.search(r'([A-Za-z]+)\s+(\d{1,2}),\s+(20\d\d)',self.context+' '+title)
   if m:
    if int(m[3])<2026:return
    months='January February March April May June July August September October November December'.split()
    if m[1] in months:x['issue']=f'{m[3]}-{months.index(m[1])+1:02d}-{int(m[2]):02d}'
   elif not re.search(r'202[6-9]|203\d',url):return
  self.links.append(x)
def parse(src,b):
 p=Index(src);p.feed(b.decode('utf-8-sig',errors='replace'));p.close()
 if not p.links:raise ValueError('Не найдены записи 2026+ · проверьте разметку и доступ')
 out={}
 for x in p.links:
  k=key(x)
  if k in out and out[k]['url']!=x['url']:raise ValueError('Разные ссылки для '+k)
  out[k]=x
 return list(out.values())
def fetch(src):
 with urlopen(Request(URL[src],headers={'User-Agent':'Predictions/0.4.4.7 public-index-monitor'}),timeout=15) as f:
  if not valid(src,f.url):raise ValueError('Unexpected domain')
  b=f.read(8000001)
  if len(b)>8000000:raise ValueError('Index too large')
  return b
def connect(path):
 db=sqlite3.connect(path,timeout=10)
 db.executescript('''CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY,doc TEXT,rev INTEGER,seen TEXT,origin TEXT,signature TEXT,payload TEXT,UNIQUE(doc,rev));
 CREATE TABLE IF NOT EXISTS polls(seq INTEGER PRIMARY KEY,src TEXT,seen TEXT,state TEXT,total INTEGER,added INTEGER,detail TEXT);
 CREATE TABLE IF NOT EXISTS pages(hash TEXT PRIMARY KEY,body BLOB);''')
 return db
def ingest(db,rows,origin,stamp):
 n=0
 for x in rows:
  doc=key(x)
  if not doc or not valid(x['source'],x['url']):raise ValueError('Invalid record')
  sig=sha((' '.join(x['title'].casefold().split())+'|'+x['url']+'|'+(x.get('issue') or '' if x['source']=='BSEE' else '')).encode())
  prev=db.execute('SELECT rev,signature FROM events WHERE doc=? ORDER BY rev DESC LIMIT 1',(doc,)).fetchone()
  if prev and (prev[1]==sig or origin=='seed'):continue
  rev=prev[0]+1 if prev else 1
  data=dict(x,scope='GEO:AREA:PANAMA' if x['source']=='ACP' else 'US_GULF_OFFSHORE',status='REVIEW_REQUIRED',candidate=None)
  if x['source']=='ACP':
   if re.search('increase.*(booking slots|number of slots)',x['title'],re.I):data['candidate']='E0528'
   elif re.search('reduction.*(slots|transits)',x['title'],re.I):data['candidate']='E0527'
  db.execute('INSERT INTO events VALUES(NULL,?,?,?,?,?,?)',(doc,rev,stamp,origin,sig,json.dumps(data,ensure_ascii=False)));n+=1
 return n
def seed(db):
 with db:return ingest(db,json.loads((ROOT/'seed.json').read_text(encoding='utf8')),'seed',now())
def poll(db,src,get=fetch):
 try:
  b=get(src);stamp=now();rows=parse(src,b);h=sha(b)
  with db:
   db.execute('INSERT OR IGNORE INTO pages VALUES(?,?)',(h,b))
   initial=not db.execute("SELECT 1 FROM polls WHERE src=? AND state='OK'",(src,)).fetchone()
   n=ingest(db,rows,'baseline' if initial else 'poll',stamp)
   db.execute("INSERT INTO polls VALUES(NULL,?,?,'OK',?,?,?)",(src,stamp,len(rows),n,h))
  return n
 except Exception as e:
  with db:db.execute("INSERT INTO polls VALUES(NULL,?,?,'ERROR',0,0,?)",(src,now(),str(e)[:250]))
  print(src,str(e),file=sys.stderr);return None
def records(db,cut=None):
 seen=set()
 for doc,rev,t,origin,p in db.execute('SELECT doc,rev,seen,origin,payload FROM events WHERE seen<=? ORDER BY seq DESC',(cut or now(),)):
  if doc in seen:continue
  seen.add(doc);yield dict(json.loads(p),document_id=doc,revision=rev,received_at=t,available_at=t,origin=origin)
def atomic(path,s):
 tmp=path.with_suffix('.tmp');tmp.write_text(s,encoding='utf8');os.replace(tmp,path)
def export(db,directory,live=False):
 rows=list(records(db));rows.sort(key=lambda x:(x['origin']=='poll',x['received_at'] if x['origin']=='poll' else '',x['source']=='ACP',x.get('issue') or '',x['document_id']),reverse=True)
 atomic(directory/'events.jsonl',''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in rows))
 h=(ROOT/'layout.html').read_text(encoding='utf8')
 status=''
 for src in URL:
  v=db.execute('SELECT seen,state,total,added,detail FROM polls WHERE src=? ORDER BY seq DESC LIMIT 1',(src,)).fetchone()
  ok=v and v[1]=='OK'
  msg=('Получено %d · изменений %d'%(v[2],v[3]) if ok else 'Сбой · '+v[4] if v else 'Опрос ещё не выполнен')
  status+=f'<article><b>{src}</b><p>{escape(msg)}</p><small>{escape(v[0][:19]+" UTC" if v else "Импорт документов через веб-поиск")}</small></article>'
 lines=''
 for x in rows:
  e=escape;src=x['source'];orig={'seed':'Подборка','baseline':'Первый опрос','poll':'Обновление'}[x['origin']]
  note=x.get('note') or x['title'];v=x.get('value')
  val='' if v is None else str(v).replace('.',',')+{'oil_shut_pct':' %','draft_m':' м','slots_day':' слота/сут','monthly_transits':' проходов'}[x['metric']]
  lines+=f"""<section data-src="{src}" data-kind="{x['origin']}"><small>{src} · {e(x.get('issue') or 'дата не извлечена')} · {orig} · v{x['revision']}</small><div><h3><a href="{e(x['url'])}" target="_blank" rel="noopener noreferrer">{e(note)}</a></h3><strong>{e(val)}</strong></div><small>{e(x['candidate'] or 'Без шаблона')} · на проверку · принято {x['received_at'][:19]} UTC</small></section>"""
 atomic(directory/'predictions_v0447.html',h.replace('~REFRESH~','<meta http-equiv="refresh" content="90">' if live else '').replace('~STATUS~',status).replace('~TIME~',now()[:19]).replace('~ROWS~',lines))
def main():
 a=argparse.ArgumentParser();a.add_argument('mode',choices=['watch','once','preview','asof']);a.add_argument('--seconds',type=int,default=3600);a.add_argument('--open',action='store_true');a.add_argument('--at');a.add_argument('--dir',type=Path,default=ROOT/'state');o=a.parse_args()
 if o.seconds<300:a.error('Минимальный интервал 300 секунд')
 o.dir.mkdir(exist_ok=True,parents=True);db=connect(o.dir/'stream.sqlite')
 if o.mode=='asof':
  if not o.at:a.error('--at required')
  t=datetime.fromisoformat(o.at.replace('Z','+00:00'))
  if not t.tzinfo:a.error('UTC offset required')
  print(json.dumps(list(records(db,t.astimezone(timezone.utc).isoformat(timespec='microseconds'))),ensure_ascii=False,indent=2));return
 seed(db);export(db,o.dir,o.mode=='watch')
 if o.open:webbrowser.open((o.dir/'predictions_v0447.html').resolve().as_uri())
 if o.mode=='preview':return
 try:
  while True:
   errors=0
   for src in URL:
    n=poll(db,src);errors+=int(n is None);print(now(),src,n,flush=True);export(db,o.dir,o.mode=='watch')
   if o.mode=='once':return int(errors>0)
   time.sleep(o.seconds)
 except KeyboardInterrupt:export(db,o.dir);return 0
if __name__=='__main__':sys.exit(main())
