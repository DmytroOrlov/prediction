"""Release integration and synthetic boundary tests."""
import json
import unittest

try:
    from .graph_api import GraphRepository, lag_total
    from .graph_viewer import standalone
except ImportError:
    from graph_api import GraphRepository, lag_total
    from graph_viewer import standalone


class ReleaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = GraphRepository.load()

    def test_inventory(self):
        c = self.g.coverage()
        self.assertEqual(len(c), 20)
        self.assertEqual(sum(r["nodes"] for r in c.values()), 15136)
        self.assertEqual(sum(sum(r[k] for k in ("CAUSAL_CANDIDATE", "FEEDBACK_CANDIDATE",
                         "PREDICTOR", "EDGE_MODIFIER", "CONSISTENCY_CONSTRAINT")) for r in c.values()), 15437)
        self.assertIn("E0551", [r["Event_ID"] for r in self.g.search("нефтяной экспорт", limit=1000)])

    def test_sanctions(self):
        r = self.g.explore("E0551", geography="Venezuela")
        self.assertEqual(r["context"]["resolved_geography"]["Geo_ID"], "GEO:ISO:VE")
        self.assertEqual(r["root_event"]["geography"]["context_status"], "UNKNOWN")
        paths = {tuple(p["link_ids"]): p for p in r["causal_paths"]}
        self.assertEqual(paths[("L01101", "L06403")]["event_ids"], ["E0551", "E2070", "E5721"])
        self.assertEqual(paths[("L01102", "L06404")]["event_ids"], ["E0551", "E2071", "E5722"])
        self.assertEqual(paths[("L01101", "L06403")]["total_lag"]["max"], 4320)
        self.assertEqual(paths[("L01102", "L06404")]["total_lag"]["status"], "UNKNOWN")
        self.assertEqual({e["source"]["From_Event_ID"] for e in r["modifiers"]}, {"E5723", "E5724"})
        self.assertTrue(r["predictors"] and r["constraints"])
        self.assertTrue(all(not e["execution_allowed"] and e["source"]["Execution_Status"] == "HYPOTHESIS_ONLY"
                            and e["route"]["Production_policy"] == "BLOCK_PENDING_TEST" for e in r["edges"]))
        self.assertEqual(r, self.g.explore("E0551", geography="Venezuela"))
        self.assertIn("HYPOTHESIS_EXPLORATION", standalone(r))
        self.assertEqual(json.loads(json.dumps(r))["root_event"], r["root_event"])

    def test_embargo(self):
        paths = {tuple(p["link_ids"]): p for p in self.g.explore("E0966")["causal_paths"]}
        for ids, events in [(("L01931", "L09723"), ["E0966", "E2900", "E7811"]),
                            (("L01932", "L09724"), ["E0966", "E2901", "E7812"])]:
            self.assertEqual(paths[ids]["event_ids"], events)
            self.assertEqual(paths[ids]["total_lag"]["status"], "UNKNOWN")

    def test_panama(self):
        for root, link in [("E0527", "L01053"), ("E0528", "L01055")]:
            r = self.g.explore(root, geography="GEO:AREA:PANAMA")
            self.assertEqual(r["root_event"]["geography"]["context_status"], "REFERENCE_MATCH")
            self.assertIn([link], [p["link_ids"] for p in r["causal_paths"]])
        self.assertTrue(any(p["feedback"] for p in self.g.explore("E0527")["causal_paths"]))

    def test_boundaries(self):
        with self.assertRaises(KeyError):
            self.g.explore("NO_SUCH_ID")
        self.assertEqual(self.g.explore("E0551", max_depth=0)["summary"]["paths"], 0)
        self.assertIn("DEPTH_LIMIT", self.g.explore("E0551", max_depth=0)["warnings"])
        self.assertIn("PATH_LIMIT", self.g.explore("E0551", max_paths=1)["warnings"])
        r = self.g.explore("E0551", max_nodes=2, max_edges=1, geography="nonexistent")
        self.assertIn("SUBGRAPH_LIMIT", r["warnings"])
        self.assertIn("UNKNOWN_OR_AMBIGUOUS_GEOGRAPHY", r["warnings"])
        self.assertLessEqual(r["summary"]["nodes"], 2)
        self.assertLessEqual(r["summary"]["edges"], 1)


def node(k, direction="UP", opposite=""):
    return {"Event_ID": k, "Metric_or_Event": "test metric", "Scope_Label_Raw": "test scope",
            "Direction": direction, "Opposite_ID": opposite, "Категория": "test"}


def edge(k, a, b, cls="CAUSAL_CANDIDATE", target=""):
    return {"Link_ID": k, "From_Event_ID": a, "To_Event_ID": b, "Relation_Class": cls,
            "Target_Link_ID": target, "Temporal_Mode": "FORWARD",
            "Lag_Encoding": "HOURS_EXACT", "Lag_min_hours": "1", "Lag_max_hours": "2"}


class SyntheticTests(unittest.TestCase):
    def setUp(self):
        nodes = [node("A"), node("B"), node("C"), node("D", opposite="E"), node("E", "DOWN", "D"), node("M"), node("Z")]
        edges = [edge("1","A","B"), edge("2","A","C"), edge("3","B","D"),
                 edge("4","C","D"), edge("5","D","A"), edge("6","C","E"),
                 edge("7","M","D","EDGE_MODIFIER","3"),
                 edge("8","M","A","PREDICTOR"), edge("9","D","E","CONSISTENCY_CONSTRAINT")]
        reg = [{"Link_ID": e["Link_ID"], "Target_direction": "DOWN" if e["To_Event_ID"] == "E" else "UP"} for e in edges]
        self.g = GraphRepository(nodes, edges, registry=reg)

    def test_alternatives_and_cycle(self):
        r = self.g.explore("A")
        self.assertEqual(len([p for p in r["causal_paths"] if p["event_ids"][-1]=="D"]), 2)
        self.assertTrue(r["cycles"])
        self.assertTrue(r["contradictions"])
        self.assertTrue(r["reached_constraint_candidates"])
        self.assertEqual(r["modifiers"][0]["conditions"]["status"], "UNKNOWN")
        self.assertFalse(any("7" in p["link_ids"] or "8" in p["link_ids"] or "9" in p["link_ids"]
                             for p in r["causal_paths"]))
        self.assertEqual(self.g.explore("Z")["causal_paths"], [])

    def test_dependency_status_survives_extension(self):
        nodes = [node(k) for k in ("A", "B", "C", "D")]
        edges = [edge("1","A","B"), edge("2","B","C"), edge("3","D","A")]
        registry = [{"Link_ID": "1", "Conditional_upstream_Link_ID": "3"}]
        g = GraphRepository(nodes, edges, registry=registry)
        paths = {tuple(p["link_ids"]): p for p in g.explore("A")["causal_paths"]}
        for key in (("1",), ("1","2")):
            self.assertEqual(paths[key]["dependency_status"], "UNKNOWN")
            self.assertEqual(paths[key]["unmet_dependencies"], [{"link_id":"1","required_link_id":"3"}])
        p = next(p for p in g.explore("D")["causal_paths"] if p["link_ids"] == ["3","1","2"])
        self.assertEqual(p["dependency_status"], "NO_UNMET_RECORDED_DEPENDENCY")

    def test_lag_unknown(self):
        e = edge("1","A","B")
        e["Lag_min_hours"] = ""
        self.assertEqual(lag_total([e])["status"], "UNKNOWN")

    def test_modifier_source(self):
        r = self.g.explore("M")
        self.assertEqual(r["causal_paths"], [])
        self.assertTrue(r["modifiers"])
        self.assertFalse(any(e["traversed"] for e in r["edges"]))


if __name__ == "__main__":
    unittest.main()
