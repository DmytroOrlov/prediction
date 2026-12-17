from balance import *
import unittest,tempfile,copy
snap=ROOT/'snapshot'
s=json.loads((snap/'league.json').read_text(encoding='utf8'))
c=next(c for c in s['cards'] if c['key']==STOCK)
v=json.loads((snap/'balance_inputs.json').read_text())[c['source_hash']]
def examples(n):
 return [dict(target=str(FIRST+timedelta(weeks=i)),values={k:90 if k=='balance' else 80 for k in NAMES},result={'actual':100}) for i in range(n)]
class BalanceTests(unittest.TestCase):
 def test_origin(self):
  p=proposal(c,v,datetime(2026,12,18,tzinfo=timezone.utc))
  self.assertEqual(p['values']['balance'],428039)
  self.assertEqual(p['values']['net'],424819)
  self.assertEqual(p['parts']['WCSSCUS2'],473)
  self.assertIsNone(proposal(c,v,datetime(2026,12,19,tzinfo=timezone.utc)))
 def test_gate(self):
  self.assertEqual(evaluate(examples(52),LAST)['status'],'collecting')
  self.assertEqual(evaluate(examples(52),DECISION)['status'],'pass')
  self.assertEqual(evaluate(examples(46),DECISION)['status'],'insufficient')
  self.assertEqual(evaluate(examples(49),DECISION)['status'],'insufficient')
  bad=examples(52)
  for card in bad:card['values']['trend']=99
  self.assertEqual(evaluate(bad,DECISION)['status'],'fail')
 def test_blocks(self):
  x=examples(52)
  for r in x[:26]:r['values']['trend']=91
  self.assertEqual(evaluate(x,DECISION)['status'],'fail')
 def test_duplicate(self):
  self.assertEqual(evaluate(examples(1)*52,DECISION)['n'],1)
 def test_score(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=Path(tmp);z=copy.deepcopy(s);z['time']='2026-12-30T20:00:00+00:00'
   card=next(x for x in z['cards'] if x['key']==STOCK)
   card['result']=dict(actual=428039,status='miss',receipt={})
   a=run(d,z)
   self.assertEqual(a['metrics']['mae']['balance'],0)
   card['result']['actual']=404000
   self.assertEqual(run(d,z)['head'],a['head'])
