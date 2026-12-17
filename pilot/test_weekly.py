from weekly import *
import unittest,tempfile,copy
seed=ROOT/'snapshot/energy_log.jsonl'
data={x['data']['src']:x['data'] for x in map(json.loads,seed.read_text(encoding='utf8').splitlines()) if x['type']=='release'}
def ts(d):return datetime.fromisoformat(d+'T21:00:00+00:00')
class Weekly(unittest.TestCase):
 def setUp(self):
  tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.d=Path(tmp.name)
  self.x=cycle(self.d,ts('2026-12-17'),data.get,seed)
 def test_idempotent(self):
  self.assertEqual(len(self.x['cards']),20)
  self.assertEqual(self.x['head'],cycle(self.d,ts('2026-12-18'),data.get)['head'])
  self.assertTrue(all(c['target']=='2026-12-25' for c in self.x['cards']))
 def test_missing(self):
  x=cycle(self.d,ts('2027-01-25'),data.get)
  self.assertTrue(all(c['result']['status']=='missing' for c in x['cards']))
 def test_first(self):
  def feed(s):
   if s!='stocks':raise OSError()
   r=copy.deepcopy(data[s]);r.update(period='2026-12-25',release='2026-12-30',sha256='test')
   r['data']['WCESTUS1'][0]=421444
   return r
  x=cycle(self.d,ts('2026-12-30'),feed)
  z=x['stats']['WCESTUS1']
  self.assertEqual((z['n'],z['mae'],z['hits'],z['control_mae']),(1,0,1,1037))
  self.assertEqual(x['stats']['WCRFPUS2']['n'],0)
  def revised(s):
   r=feed(s);r['sha256']='changed';r['data']['WCESTUS1'][0]=410000;return r
  self.assertEqual(cycle(self.d,ts('2026-12-31'),revised)['stats'],x['stats'])
 def test_reject(self):
  with self.assertRaises(ValueError):parse('gas',b'<html>restricted</html>')
  with self.assertRaises(ValueError):parse('flow',b'<html>restricted</html>')
