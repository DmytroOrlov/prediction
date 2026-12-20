import unittest
from .news_b1 import read_v2, RecognizerB1,group_b1
from .graph_api import GraphRepository
from .news_index import candidate

class B1Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph=GraphRepository.load()
    def recognizer(self,ids):
        graph=self.graph
        class Index:
            def retrieve(self,text,k):
                return [candidate(graph.get_event(e),i,0.96-i*.03,"test",.87) for i,e in enumerate(ids,1)]
        return RecognizerB1(graph,Index(),mode="rules")
    def test_v2_frozen(self):
        dev,test=read_v2("dev"),read_v2("test")
        self.assertGreaterEqual(len(dev)+len(test),80)
        a,b=({r["episode_id"] for r in rows} for rows in (dev,test))
        self.assertFalse(a&b);self.assertGreaterEqual(len(a|b),25)
        cats={self.graph.get_event(e)["Категория"] for r in dev+test for e in r["acceptable_event_ids"]}
        self.assertGreaterEqual(len(cats),10)
    def test_denials_rejected_by_final_verifier(self):
        rec=self.recognizer(["E0551"])
        for t in ["Government will not impose oil export sanctions.", "Government does not plan to announce oil export sanctions.",
                  "Government announces it will not impose oil export sanctions.", "Government rejects proposal to impose oil export sanctions."]:
            r=rec.recognize(t)
            self.assertFalse(r["events"],t)
            self.assertEqual(r["event_status"],"DENIED")
        self.assertTrue(rec.recognize("Government announces oil export sanctions, but will not raise tariffs.")["events"])
        r=rec.recognize("Government will not cut taxes, but announces oil export sanctions.")
        self.assertEqual(r["events"][0]["event_status"],"ANNOUNCED")
    def test_boj_surprise_required(self):
        rec=self.recognizer(["E0005","E0006"])
        self.assertFalse(rec.recognize("Bank of Japan raises interest rates to 0.25%.")["events"])
        r=rec.explore("Bank of Japan surprises markets with new interest rate hike.",depth=3)
        self.assertEqual([e["event_id"] for e in r["events"]],["E0005"])
        paths=r["research"][0]["exploration"]["causal_paths"]
        self.assertEqual(len(paths),7)
        self.assertTrue(all(not p["execution_allowed"] for p in paths))
    def test_geo_single_mention_not_affected(self):
        rec=self.recognizer(["E0551"])
        r=rec.recognize("Japan announces oil export sanctions.")
        self.assertTrue(r["events"])
        self.assertIsNone(r["events"][0]["affected_geo_id"])
    def test_groups_without_geo_and_repeated_events(self):
        def row(id,day,text):return {"record_id":id,"events":[{"event_id":"E0005","published_date":day,"evidence":[{"text":text}],"source":{}}]}
        rows=[row("a","2024-07-31","Bank of Japan surprises markets with a new rate hike"),
              row("b","2024-07-31","Bank of Japan surprises markets with a rate hike"),
              row("c","2025-01-31","Bank of Japan surprises markets with a rate hike")]
        self.assertEqual(sorted(len(g["sources"]) for g in group_b1(rows)),[1,2])
