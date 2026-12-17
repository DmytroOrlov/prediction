import unittest,tempfile,copy
from forecasts import *
from model import build
rows=list(map(json.loads,(ROOT/'snapshot/facts.jsonl').read_text(encoding='utf8').splitlines()))
def run(d,dt,rs=rows):
 t=at(dt)
 return update(d,build(rs,t),rs,t)
def january():
 r=copy.deepcopy(next(r for r in rows if r['document_id']=='ACP:2026:041'))
 r.update(document_id='TEST',issue='2027-02-08',available_at='2027-02-08T19:00:00Z',waters_hours=20.24)
 r['facts'][0].update(period='2027-01',value=1054)
 return rows+[r]
class ForecastTests(unittest.TestCase):
 def setUp(self):
  tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.d=Path(tmp.name)
  self.first=run(self.d,'2026-12-18')
 def test_freeze(self):
  self.assertEqual(len(self.first['cards']),2)
  self.assertEqual(self.first['hash'],run(self.d,'2026-12-27')['hash'])
  self.assertIsNone(self.first['scores']['waters']['accuracy'])
 def test_outcome(self):
  self.assertEqual(run(self.d,'2027-02-08',january())['scores']['traffic']['scored'],0)
  x=run(self.d,'2027-02-09',january())
  self.assertEqual(x['scores']['traffic']['error'],0)
  self.assertGreater(x['scores']['traffic']['control_error'],0)
  self.assertEqual(x['scores']['waters']['accuracy'],0)
  rs=january();rs[-1]['facts'][0]['value']=990
  self.assertEqual(run(self.d,'2027-02-10',rs)['scores']['traffic']['error'],0)
 def test_cancel(self):
  rs=copy.deepcopy(rows)
  next(r for r in rs if r['document_id']=='ACP:2026:044')['facts'][0]['value']=15.1
  self.assertIn('cancelled',[x['result']['status'] for x in run(self.d,'2026-12-29',rs)['cards']])
  with tempfile.TemporaryDirectory() as d:
   run(Path(d),'2026-12-18')
   self.assertNotIn('cancelled',[x['result']['status'] for x in run(Path(d),'2027-01-05',rs)['cards']])
 def test_late(self):
  self.assertTrue(all(x['result']['status']=='missing' for x in run(self.d,'2027-04-04')['cards']))
 def test_change(self):
  p=self.d/'forecast_log.jsonl'
  p.write_text(p.read_text(encoding='utf8').replace('20.24','21.24'),encoding='utf8')
  with self.assertRaises(ValueError):run(self.d,'2026-12-19')
 def test_seed(self):
  with tempfile.TemporaryDirectory() as d:
   t=at('2026-12-20')
   x=update(Path(d),build(rows,t),rows,t,initial=ROOT/'snapshot/forecast_log.jsonl')
   self.assertEqual(len(x['cards']),2)
