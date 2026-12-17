from fetchdocs import *
from html import unescape
import shutil
MONTH="January February March April May June July August September October November December".split()
M='(?:'+'|'.join(MONTH)+')'
D=M+r' \d{1,2}, 20\d\d'
def date(s):
 m,d,y=s.replace(',','').split()
 return datetime(int(y),MONTH.index(m)+1,int(d)).date().isoformat()
def read(b,src):
 if src=='ACP':
  if not b.startswith(b'%PDF'):raise ValueError('Ожидался PDF')
  if shutil.which('pdftotext'):
   t=subprocess.run(['pdftotext','-layout','-','-'],input=b,capture_output=True,check=True,timeout=18).stdout.decode()
  else:
   import pypdf,io
   t=' '.join(p.extract_text(extraction_mode='layout') for p in pypdf.PdfReader(io.BytesIO(b)).pages[:10])
 else:t=unescape(re.sub('<[^>]+>',' ',b.decode(errors='replace')))
 return ' '.join(t.split())
labels={'draft_m':('Осадка Neopanamax','м','Морские перевозки · загрузка судов'),'slots_day':('Слоты всего','в сутки','Логистика · доступность прохода'),'panamax_slots':('Слоты Panamax при ремонте','в сутки','Логистика · шлюзы Гатун'),'monthly_transits':('Океанские транзиты','за месяц','Логистика · фактический трафик'),'oil_shut_pct':('Остановка добычи нефти','%','Энергетика · предложение нефти'),'gas_shut_pct':('Остановка добычи газа','%','Энергетика · предложение газа')}
def extract(x,t):
 out=[]
 issue=x.get('issue')
 def add(k,v,m,kind,when=None,end=None,period=None):
  out.append(dict(metric=k,value=v,unit=labels[k][1],channel=labels[k][2],kind=kind,effective=when,end=end,period=period,evidence=m.group()[:350],offset=m.start(),candidate='E0528' if k=='slots_day' and 'increase' in x['title'].lower() else None))
 if x['source']=='BSEE':
  for k,u in [('oil_shut_pct','BOPD'),('gas_shut_pct','MMCFD')]:
   m=re.search(r'Shut-in [\d,.]+ \('+u+r'\) ([\d.]+)\s*%',t,re.I)
   if m and 0<=float(m[1])<=100:add(k,float(m[1]),m,'estimate',period=issue)
 else:
  im=re.search(D,t[:420])
  issue=date(im[0]) if im else None
  a=re.search(r'Operations Summary\s*[-–—]?\s*('+M+r') (20\d\d)',t[:600],re.I)
  m=re.search(r'Total\s*:?\s+([\d,]+) \d+\.\d+ 100\b',t)
  if a and m and 'Oceangoing Transits' in t[:m.start()]:
   add('monthly_transits',int(m[1].replace(',','')),m,'observed',period=f'{a[2]}-{MONTH.index(a[1].title())+1:02}')
  if 'operations summary' not in x['title'].lower() and not a and 'Neopanamax' in t and 'postpone' not in t.lower():
   for m in re.finditer(r'effective ('+D+r'|immediately),? (?:and until further notice,? )?the maximum authorized draft.{0,90}?will be (?:adjusted to )?(\d+\.\d+) m(?:eters)?\b',t,re.I):
    add('draft_m',float(m[2]),m,'announced',issue if m[1].lower()=='immediately' else date(m[1]))
   m=re.search(r'draft for vessels transiting the Neopanamax Locks is hereby set effective immediately.{0,40}?at (\d+\.\d+) m',t,re.I)
   if m:add('draft_m',float(m[1]),m,'announced',issue)
  m=re.search(r'will remain in effect in the Neopanamax',t)
  if m:
   z=re.search(r'maximum authorized draft of ([\d.]+) m .{0,35}will remain in effect',t)
   if z:add('draft_m',float(z[1]),z,'retained',period=issue)
  m=re.search(r'total daily capacity (?:will increase )?to (\d+) transit slots across the Neopanamax and Panamax',t,re.I)
  a=re.search(r'For booking dates beginning ('+D+'), until further notice',t,re.I) or re.search(r'booking dates beginning ('+D+')',t,re.I)
  if m and a:
   add('slots_day',int(m[1]),m,'booking',date(a[1]))
   out[-1]['date_evidence']=a[0]
  a=re.search(r'Beginning at (\d{4}) hours on (?:\w+, )?('+D+r'), until (\d{4}) hours on (?:\w+, )?('+D+')',t)
  m=re.search(r'number of slots available in the Panamax Locks will be reduced to (\d+) during this maintenance period',t,re.I)
  if a and m and 'Lane of Gatun Locks' in t:
   def at(d,h):return date(d)+'T'+h[:2]+':'+h[2:]+':00-05:00'
   add('panamax_slots',int(m[1]),m,'maintenance',at(a[2],a[1]),at(a[4],a[3]))
   out[-1]['date_evidence']=a[0]
 return issue,out
def process(rows,d,online=True):
 cache=d/'cache'
 if online:batch(rows,cache)
 result=[]
 for x in rows:
  p=path(cache,x)
  r={k:x[k] for k in ('document_id','revision','source','scope','url','title','received_at')}
  r.update(status='REVIEW_REQUIRED',facts=[],issue=None)
  try:
   b=p.read_bytes()
   r.update(content_sha256=sha(b),available_at=max(x['received_at'],datetime.fromtimestamp(p.stat().st_mtime,timezone.utc).isoformat(timespec='microseconds')))
   t=read(b,x['source'])
   r['issue'],r['facts']=extract(x,t)
   if x['source']=='ACP':
    from forecasts import waters
    waters(r,t)
   r['state']='postponed' if 'postpone' in t.lower() and 'draft' in t.lower() and 'maximum authorized draft' in t.lower() else 'parsed' if r['facts'] else 'unmatched'
  except Exception as e:r.update(state='error',reason=str(e)[:160])
  result.append(r)
 atomic(d/'facts.jsonl',''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in result))
 return result
def dashboard(rs,d,live=False,health=''):
 states={'parsed':'Есть показатели','error':'Ошибка чтения','unmatched':'Вне правил','postponed':'Перенос срока'}
 kinds={'observed':'Итог месяца','estimate':'Оценка на дату отчёта','announced':'Объявленный срок','retained':'Сохранён лимит на дату сообщения','booking':'Даты бронирования с','maintenance':'Ремонт'}
 e=escape
 cards=''
 for r in sorted(rs,key=lambda r:r.get('issue') or '',reverse=True):
  src=r['source'];st=r['state']
  cards+=f"""<section data-src="{src}" data-state="{st}" data-tags="{' '.join(f['metric'] for f in r['facts'])}"><small>{src} · {r['issue'] or 'Без даты'} · {states[st]}</small><h3><a target="_blank" rel="noopener" href="{e(r['url'])}">{e(r['title'])} ↗</a></h3>"""
  if st=='postponed':cards+='<p>Есть перенос срока. Проверьте связанные извещения перед применением лимита.</p>'
  if st=='error':cards+=e(r['reason'])
  for f in r['facts']:
   when=(f['period'] or f['effective'] or 'дата неизвестна')+(' → '+f['end'] if f['end'] else '')
   cards+=f"""<aside><div><b>{labels[f['metric']][0]}</b><strong>{str(f['value']).replace('.',',')} {f['unit']}</strong></div>{kinds[f['kind']]} · {when}<br><small>{f['channel']}</small><details><summary>Фрагмент источника</summary>{e(f['evidence'])}<br>{e(f.get('date_evidence',''))}</details></aside>"""
  cards+='</section>'
 n=sum(bool(r['facts']) for r in rs);total=sum(len(r['facts']) for r in rs)
 opts=lambda a:''.join(f'<option value="{k}">{v}</option>' for k,v in a.items())
 head=(ROOT/'layout.html').read_text(encoding='utf8').split('<header>')[0].replace('~REFRESH~','<meta http-equiv="refresh" content="90">' if live else '')
 h=head+f"""<style>aside{{border-top:1px solid #dfe8e4;padding:10px 0}}summary{{cursor:pointer;color:#19675d}}details{{font-size:14px}}nav{{justify-content:flex-start}}select{{max-width:100%}}strong{{color:#147161}}section[data-state=postponed]{{border-color:#ce912e}}</style>
 <header><div>Predictions <small>4.4.8 / Экономические события</small></div></header><main><small>Сформировано {now()[:19]} UTC · {e(health)}</small><h1>Панамский канал и добыча на шельфе США</h1>
 <div><article>Документы <strong>{len(rs)}</strong></article><article>С показателями <strong>{n}</strong></article><article>Значения <strong>{total}</strong></article></div>
 <p>Показаны данные на дату каждой публикации. Более поздние решения могут менять условия. Отраслевые связи предварительные. Все записи ожидают проверки.</p>
 <nav><select aria-label="Источник" id="a"><option value="">Все источники</option><option>ACP</option><option>BSEE</option></select><select id="b" aria-label="Статус"><option value="">Все статусы</option>{opts(states)}</select><select id="c" aria-label="Показатель"><option value="">Все показатели</option>{opts({k:v[0] for k,v in labels.items()})}</select><b id="num"></b></nav>{cards}
 <script>const [u,v,w]=document.querySelectorAll('select');function filterRows(){{let n=0;for(let s of document.querySelectorAll('section')){{s.hidden=!!((u.value&&u.value!==s.dataset.src)||(v.value&&v.value!==s.dataset.state)||(w.value&&!s.dataset.tags.split(' ').includes(w.value)));if(!s.hidden)n++}}document.querySelector('#num').textContent='Найдено '+n}}u.onchange=v.onchange=w.onchange=filterRows;filterRows()</script></main></html>"""
 atomic(d/'predictions_v0448.html',h)
