from stream import *
import unittest
class Test(unittest.TestCase):
 def setUp(self):
  self.db=connect(':memory:');self.assertEqual(seed(self.db),9)
 def test_seed(self):
  self.assertEqual(seed(self.db),0);self.assertEqual(len(list(records(self.db))),9)
 def test_repeated(self):
  src=lambda _:b'<a href="/new.pdf"><h3>A-51-2026</h3><div>Increase in booking slots</div></a>'
  self.assertEqual(poll(self.db,'ACP',src),1)
  t=now();self.assertEqual(poll(self.db,'ACP',src),0)
  self.assertEqual(poll(self.db,'ACP',lambda s:src(s).replace(b'new',b'changed')),1)
  self.assertEqual(next(records(self.db,t))['revision'],1);self.assertEqual(next(records(self.db))['revision'],2)
 def test_oil(self):
  a=b'<li>December 10, 2026 - <a href="/newsroom/x">MMA Monitors Gulf of America</a></li>'
  self.assertEqual(poll(self.db,'BSEE',lambda _:a),1)
  self.assertEqual(next(records(self.db))['issue'],'2026-12-10')
 def test_failure(self):
  self.assertIsNone(poll(self.db,'ACP',lambda _:b''))
  self.assertEqual(len(list(records(self.db))),9)
 def test_all(self):
  for x in json.loads((ROOT/'seed.json').read_text()):
   a=f"""<li>October {int(x['issue'][-2:])}, 2026 - <a href="{x['url']}">{x['title']}</a></li>""".encode()
   self.assertEqual(poll(self.db,x['source'],lambda _:a),0)
 def test_old(self):self.assertEqual(list(records(self.db,'2024-01-01')),[])
if __name__=='__main__':unittest.main()
