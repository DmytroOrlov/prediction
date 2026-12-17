import unittest
from model import ROOT,build,at,json
from impact import propagate,walk
rows=list(map(json.loads,(ROOT/'snapshot/facts.jsonl').read_text(encoding='utf8').splitlines()))
class Impact(unittest.TestCase):
 def setUp(self):self.state=build(rows,at('2026-12-17'))
 def test_paths(self):
  r=propagate(self.state)
  self.assertEqual(len(r['tests']),20)
  x=r['roots'][0]
  self.assertEqual(x['phase'],'scheduled')
  self.assertEqual([s['sign'] for s in x['steps'] if s['target']=='landed'],[1,1])
  self.assertEqual(len({s['target'] for s in x['steps']}),6)
  self.assertFalse(any(t['scope']=='US_GULF_OFFSHORE' for t in r['tests']))
 def test_stop(self):
  self.assertFalse(walk('draft_m',-1,disabled=['P1']))
  self.assertEqual(len(walk('draft_m',-1,disabled=['P3'])),4)
  self.assertEqual(len(walk('draft_m',-1,disabled=['P3','P7'])),2)
 def test_archive(self):
  a=propagate(build(rows,at('2026-10-14')))
  x=next(r for r in a['roots'] if r['metric']=='oil_shut_pct')
  self.assertEqual(x['steps'][0]['sign'],1)
 def test_blocks(self):
  self.assertFalse(propagate(dict(self.state,warnings=['unresolved']))['tests'])
  self.assertFalse(propagate(dict(self.state,errors=['failed']))['tests'])
 def test_no_repeat(self):
  self.state['queue']*=2
  r=propagate(self.state)
  self.assertEqual(len(r['roots']),4)
  self.assertEqual(len({v['id'] for v in r['tests']}),20)
 def test_cycle(self):
  g=[dict(source=a,target=b,id=a,sign=1) for a,b in [('a','b'),('b','a')]]
  self.assertEqual(len(walk('a',1,g)),1)
