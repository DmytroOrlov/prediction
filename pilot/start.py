from model import publish,stamp
from extract import *
def main():
 a=argparse.ArgumentParser()
 a.add_argument('mode',choices=['watch','once','preview'],nargs='?',default='watch')
 a.add_argument('--dir',type=Path,default=ROOT/'state')
 a.add_argument('--seconds',type=int,default=3600)
 a.add_argument('--no-open',action='store_true')
 o=a.parse_args()
 if o.seconds<300:a.error('Минимум 300 секунд')
 if o.mode=='preview':
  webbrowser.open((ROOT/'snapshot/predictions_v04414.html').as_uri());return
 d=o.dir.resolve();d.mkdir(exist_ok=True,parents=True)
 db=connect(d/'stream.sqlite');seed(db)
 while True:
  health=[];failed=False
  for src in URL:
   n=poll(db,src)
   failed|=n is None
   health.append(src+(' сбой' if n is None else ' доступен'))
  export(db,d)
  print('Загрузка документов…',flush=True)
  rs=process(list(records(db)),d)
  dashboard(rs,d,o.mode=='watch',' · '.join(health))
  state=publish(rs,d,stamp(now()),o.mode=='watch',' · '.join(health))
  from forecasts import update
  update(d,state,rs,stamp(state["as_of"]),o.mode=="watch",ROOT/"snapshot/forecast_log.jsonl")
  from weekly import run
  portfolio=run(d,o.mode=='watch')
  failed|=any(v.startswith('Сбой') for v in portfolio['health'].values())
  print(now(),len(rs),'документов, значений',sum(len(r['facts']) for r in rs),flush=True)
  if not o.no_open:webbrowser.open((d/'predictions_v04414.html').as_uri());o.no_open=True
  if o.mode=='once':return int(failed or any(r['state']=='error' for r in rs))
  time.sleep(o.seconds)
if __name__=='__main__':
 try:sys.exit(main())
 except KeyboardInterrupt:pass
