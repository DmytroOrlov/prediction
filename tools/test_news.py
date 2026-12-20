"""Offline regression and contract tests; model experiment is an explicit CLI run."""
import json
import unittest
from .graph_api import GraphRepository
from .news import BENCHMARK, BENCHMARK_SHA, read_benchmark, ratio
from .news_index import LexicalIndex, node_records, candidate, digest
from .news_recognizer import NewsRecognizer, EvidenceVerifier, status_of, group_episodes

class NewsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph=GraphRepository.load()
        cls.nodes=node_records(cls.graph)

    def test_frozen_split(self):
        self.assertEqual(digest(BENCHMARK),BENCHMARK_SHA)
        rows=read_benchmark("all")
        self.assertGreaterEqual(len(rows),60)
        self.assertGreaterEqual(len({r["episode_id"] for r in rows}),20)
        self.assertFalse({r["episode_id"] for r in rows if r["split"]=="dev"} &
                         {r["episode_id"] for r in rows if r["split"]=="test"})
        for r in rows:
            for eid in r["retrieval_event_ids"]+r["acceptable_event_ids"]:
                self.assertIsNotNone(self.graph.get_event(eid))

    def test_full_lexical(self):
        self.assertEqual(len(self.nodes),15136)
        idx=LexicalIndex(self.nodes)
        result=idx.retrieve("нефтяной экспорт санкции")
        self.assertTrue(result)
        self.assertIsNone(result[0]["cosine_similarity"])
        self.assertEqual(result,idx.retrieve("нефтяной экспорт санкции"))

    def test_statuses(self):
        examples={"ANNOUNCED":"Government announces oil export sanctions",
                  "PLANNED":"Government plans to announce tariffs",
                  "DISCUSSED":"Government discusses oil export sanctions",
                  "DENIED":"Government denies imposing sanctions",
                  "CANCELLED":"Company cancels merger",
                  "POTENTIAL_CONSEQUENCE":"Oil exports could fall",
                  "OCCURRED":"Government bans rice exports",
                  "UNKNOWN":"The weather today"}
        for expected,phrase in examples.items():
            with self.subTest(phrase=phrase):self.assertEqual(status_of(phrase)[0],expected)

    def test_verifier_and_integration(self):
        candidates=[candidate(self.graph.get_event(e),i,0.95-i*.02,"mock",.82)
                    for i,e in enumerate(("E0551","E0966"),1)]
        class Mock:
            def retrieve(self,text,top_k=10):return candidates[:top_k]
        rec=NewsRecognizer(self.graph,Mock())
        text="Government announces sanctions on oil tankers"
        result=rec.explore(text,depth=2)
        self.assertEqual([e["event_id"] for e in result["events"]],["E0551"])
        self.assertIsNone(result["events"][0]["event_date"])
        self.assertEqual(result["events"][0]["event_status"],"ANNOUNCED")
        self.assertEqual(result["research"][0]["interpretation"],"CONDITIONAL_SCENARIO")
        paths=result["research"][0]["exploration"]["causal_paths"]
        self.assertTrue(paths)
        self.assertTrue(all(not p["execution_allowed"] for p in paths))
        self.assertTrue(any("FULL_EMBARGO_NOT_ESTABLISHED" in c["reasons"] for c in result["checks"]))
        self.assertFalse(rec.recognize("Government discusses oil export sanctions")["events"])
        self.assertFalse(rec.recognize("")["events"])

    def test_dedup_needs_more_than_event_id(self):
        def record(id,day,geo,phrase):
            return {"record_id":id,"events":[{"event_id":"E0551","published_date":day,
                      "affected_geo_id":geo,"evidence":[{"text":phrase}],"source":{"source":id}}]}
        rows=[record("a","2025-12-16","VE","oil export sanctions on tankers announced"),
              record("b","2025-12-17","VE","new oil export sanctions on tankers announced"),
              record("c","2026-01-16","VE","oil export sanctions on tankers announced"),
              record("d","2025-12-17","IR","oil export sanctions on tankers announced"),
              record("e","2025-12-17",None,"oil export sanctions on tankers announced")]
        groups=group_episodes(rows)
        self.assertEqual(sorted(len(g["sources"]) for g in groups),[1,1,1,2])
        self.assertIsNone(ratio(0,0)["value"])

if __name__=="__main__":unittest.main()
