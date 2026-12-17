import unittest,tempfile
from model import *
rows=list(map(json.loads,(ROOT/'snapshot/facts.jsonl').read_text(encoding='utf8').splitlines()))
def state(day):return build(rows,at('2026-'+day))['metrics']
class Dynamic(unittest.TestCase):
 def test_draft(self):
  for day,x in [('08-27',14.78),('09-03',14.63),('10-01',14.94),('12-17',15.24),('12-27',14.94)]:
   self.assertEqual(state(day)['draft_m']['current']['value'],x)
 def test_windows(self):
  self.assertEqual(state('07-22')['panamax_slots']['status'],'active')
  self.assertEqual(state('07-23')['panamax_slots']['status'],'ended')
  self.assertEqual(state('11-11')['slots_day']['current']['value'],33)
  self.assertEqual(state('11-12')['slots_day']['current']['value'],34)
 def test_delta(self):
  s=state('12-17')
  self.assertEqual(s['oil_shut_pct']['delta'],-6.21)
  self.assertEqual(s['oil_shut_pct']['status'],'archive')
  self.assertEqual(s['monthly_transits']['delta'],50)
 def test_ledger(self):
  with tempfile.TemporaryDirectory() as td:
   d=Path(td)
   self.assertFalse(ledger(d,rows,at('2026-12-16')))
   self.assertEqual(len(ledger(d,rows,at('2026-12-18'))),53)
   self.assertEqual(sqlite3.connect(d/'versions.sqlite').execute('select count(*) from log').fetchone()[0],53)
