from predictions_v0446 import *
import unittest
class Checks(unittest.TestCase):
 def setUp(self):self.d=read();self.f=freeze(self.d)
 def test_replication(self):
  self.assertEqual(self.f,json.loads((ROOT/'frozen.json').read_text()))
  self.assertEqual(score(self.f,self.d),json.loads((ROOT/'results.json').read_text()))
 def test_delay(self):
  self.assertFalse(score(self.f,self.d,'2024-08-09')['groups']['total'])
  self.assertEqual(len(score(self.f,self.d,'2024-08-10')['groups']['total']),1)
 def test_oil(self):
  self.assertFalse(score(self.f,self.d,'2024-09-11')['groups']['oil'])
  self.assertEqual(len(score(self.f,self.d,'2024-09-12')['groups']['oil']),1)
 def test_future(self):
  self.d['traffic'][-1]['total']=5000
  self.d['oil'][-1]['percent']=0
  self.assertEqual(freeze(self.d),self.f)
 def test_sequential(self):
  self.d['traffic'][7]['total']=5000
  self.assertEqual(freeze(self.d)['payload']['canal'][:2],self.f['payload']['canal'][:2])
  self.assertEqual(train(self.d),self.f['payload']['fit'])
 def test_maintenance(self):
  self.assertEqual([x[1] for x in self.f['payload']['canal'][1]['schedule']],[34,34,25,25]+[35]*27)
 def test_digest(self):
  self.f['payload']['fit']['share']=1
  with self.assertRaises(ValueError):score(self.f,self.d)
 def test_gap(self):
  self.d['slots'].pop(0)
  with self.assertRaises(ValueError):freeze(self.d)
 def test_mae(self):
  m=score(self.f,self.d)['mae']
  self.assertAlmostEqual(m['oil']['adjusted'],2.21)
  self.assertTrue(all(x['base']<x['adjusted'] for x in m.values()))
if __name__=='__main__':unittest.main()
