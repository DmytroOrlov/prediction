from league import *
import tempfile,unittest,copy
from weekly import run,parse
snap=ROOT/'snapshot'
sample=json.loads((snap/'portfolio.json').read_text(encoding='utf8'))
class Competition(unittest.TestCase):
 def setUp(self):
  tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.d=Path(tmp.name)
  self.x=copy.deepcopy(sample)
 def compute(self,s='2026-12-18'):
  return cycle(self.d,self.x,datetime.fromisoformat(s+'T12:00:00+00:00'),{},{},snap/'league_log.jsonl')
 def test_registered(self):
  rows,h=self.compute()
  self.assertEqual(len(rows),22)
  self.assertEqual(sum(len(x['values']) for x in rows),89)
  self.assertEqual(board(rows),{})
  self.assertEqual(h,self.compute()[1])
  self.assertEqual(next(x for x in rows if x['key']=='waters')['values']['season'],20.3)
 def test_same_actual(self):
  self.compute()
  p=self.x['cards'][0];p['result']=dict(status='hit',actual=p['point'])
  self.assertEqual(board(self.compute()[0]),{})
  rows,h=self.compute('2026-12-30')
  b=board(rows)[p['key']]
  self.assertEqual(b['mae']['pilot'],0)
  self.assertEqual(b['best'],['pilot'])
  self.assertIsNone(b['leader'])
  p['result']['actual']=1
  self.assertEqual(self.compute('2026-12-31')[1],h)
 def test_late(self):
  x=self.x['cards'][0]
  self.assertIsNone(plan(x,datetime.fromisoformat('2026-12-20T12:00:00+00:00'),{x['sha256']:{x['key']:[10,100]}},{}))
 def test_tie(self):
  p=dict(values=dict(a=2,b=4),key='x',unit='u',name='x')
  p['result']=measure(p,3)
  self.assertIsNone(board([p]*8)['x']['leader'])
  p['result']=measure(p,2)
  self.assertEqual(board([p]*8)['x']['leader'],'a')
  q=copy.deepcopy(p);q['values'].pop('b')
  self.assertEqual(board([p]*8+[q])['x']['n'],8)
 def test_month(self):
  self.assertEqual(offset('2027-01',-12),'2026-01')
 def test_new(self):
  x=self.x['cards'][0]
  p=plan(x,datetime.fromisoformat('2026-12-18T12:00:00+00:00'),{x['sha256']:{x['key']:[-2074,422034]}},{})
  self.assertEqual(p['values']['trend'],420407)
