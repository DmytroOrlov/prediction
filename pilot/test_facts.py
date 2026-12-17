from extract import *
import unittest
class Extraction(unittest.TestCase):
 def test_multiple(self):
  t='May 1, 2026 Neopanamax effective immediately, the maximum authorized draft will be 14.94 m. for booking dates beginning May 24, 2026. total daily capacity will increase to 34 transit slots across the Neopanamax and Panamax. For booking dates beginning May 12, 2026, until further notice'
  _,fs=extract(dict(source='ACP',title='Increase'),t)
  self.assertEqual([(x['value'],x['effective']) for x in fs],[(14.94,'2026-05-01'),(34,'2026-05-12')])
 def test_hold(self):
  self.assertEqual(extract(dict(source='ACP',title='Draft'),'Neopanamax postponement effective immediately, the maximum authorized draft will be 14.94 m')[1],[])
 def test_no_seed(self):
  self.assertEqual(extract(dict(source='BSEE',value=99),'Rigs 12%')[1],[])
 def test_snapshot(self):
  rows=[json.loads(line) for line in (ROOT/'snapshot/facts.jsonl').read_text(encoding='utf8').splitlines()]
  self.assertEqual(len(set(x['document_id'] for x in rows)),53)
  for s in json.loads((ROOT/'seed.json').read_text(encoding='utf8')):
   if s['value'] is None:continue
   r=next(r for r in rows if r['url']==s['url'])
   self.assertTrue(any(f['metric']==s['metric'] and f['value']==s['value'] for f in r['facts']))
if __name__=='__main__':unittest.main()
