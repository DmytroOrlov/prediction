"""Изолированная приёмка по docs/dependencies/ACCEPTANCE.md."""
import unittest

from .core import (DATA, ENDS, OBJECT, RECORD, REFERENCE, Registry, kits, load,
                   read_json, references)

ON = "2023-12-20"
FIRST = "2023-01-01T00:00:00Z"


def relation(consumer, source, stage="чип", **changes):
    fact = dict(id=consumer + source, product="тестовая деталь", sector="проверка",
                family="сборка", stage=stage, scope=f"{consumer} через {source}",
                status="test", since="2023-01-01", until="2025-01-01", recorded=FIRST,
                consumers=[consumer], source=source, evidence={}, use="вход",
                limit="общая квота", check="подтвердить происхождение")
    fact.update(changes)
    return fact


def sample(*facts):
    objects = {k: {"role": "resource" if k in "FH" else "process", "label": k}
               for k in "LABKFH"}
    return {"objects": objects, "records": list(facts)}


def model(*facts):
    return Registry(synthetic=True).add(sample(*facts))


def routes(graph, node, reverse=False):
    return {"".join(p.nodes) for p in graph.paths(node, reverse)}


class Architecture(unittest.TestCase):
    def test_A1(self):
        graph = model(relation("L", "A"), relation("A", "F")).snapshot(ON)
        self.assertEqual(routes(graph, "L"), {"LA", "LAF"})
        self.assertEqual(routes(graph, "F", True), {"FA", "FAL"})
        for pair in ("FL", "ALX", "AA"):
            with self.assertRaisesRegex(ValueError, "концы"):
                model(relation(pair[0], pair[1:]))

    def test_A2(self):
        inputs = [relation("L", "A"), relation("L", "B"), relation("A", "F")]
        quota = {"F": 80, "H": 20}
        shared = model(*inputs, relation("B", "F")).snapshot(ON)
        self.assertEqual(shared.common("A", "B"), ["F"])
        self.assertEqual(shared.available("L", "чип", quota), 80)
        separate = model(*inputs, relation("B", "H")).snapshot(ON)
        self.assertEqual(separate.available("L", "чип", quota), 100)
        unknown = model(*inputs).snapshot(ON)
        self.assertEqual(unknown.common("A", "B"), [])
        self.assertIsNone(unknown.available("L", "чип", quota))
        self.assertEqual(kits(100, {"чип": 1, "экран": 1},
                              {"чип": 120, "экран": 90}), 90)

    def test_A3(self):
        old = relation("A", "F", until="2023-03-01")
        fix = dict(old, until="2023-02-01", recorded="2023-02-10T00:00:00Z")
        reg = model(fix, old)
        before = reg.snapshot("2023-02-05", "2023-02-09T23:59:59Z")
        self.assertEqual(routes(before, "A"), {"AF"})
        self.assertIsNone(before.available("A", "чип", {}))
        self.assertEqual(before.available("A", "чип", {"F": 0}), 0)
        self.assertFalse(routes(reg.snapshot("2023-02-05"), "A"))
        self.assertFalse(routes(reg.snapshot("2023-03-01", FIRST), "A"))
        batch = read_json(DATA / "batches/01.json")
        batch["records"][0]["evidence"] = {}
        with self.assertRaisesRegex(ValueError, "основание"):
            Registry(references()).add(batch)
        with self.assertRaisesRegex(ValueError, "статус"):
            Registry().add(sample(old))
        self.assertFalse(load().snapshot(ON, "2023-12-20T23:59:59Z").facts)

    def test_A4(self):
        graph = load([DATA / "batches/02.json"]).snapshot(ON)
        path = ("US-LPG", "NEO", "GATUN", "PCW-RAIN")
        self.assertIn(path, [r.nodes for r in graph.paths(path[0])])
        self.assertIn(path[::-1], [r.nodes for r in graph.paths(path[-1], True)])
        for fact in graph.facts.values():
            self.assertTrue(all(fact[k] for k in ("use", "limit", "check")))

    def test_A5(self):
        doc = (DATA.parents[1] / "docs/dependencies/ACCEPTANCE.md").read_text(encoding="utf-8")
        fields = set()
        for row in doc.splitlines():
            if "| test_" in row:
                elements, why, test = map(str.strip, row.strip("|").split("|"))
                self.assertTrue(why and callable(getattr(self, test, None)), row)
                fields.update(elements.split())
        self.assertEqual(fields, RECORD | ENDS | OBJECT | REFERENCE | {"recorded"})
        original = relation("L", "A")
        with self.assertRaisesRegex(ValueError, "дубль ограничения"):
            model(original, dict(original, id="copy"))

    def test_A6(self):
        a = relation("L", "A")
        reg = model(a, relation("K", "H"))
        original = reg.snapshot(ON)
        self.assertEqual(routes(original, "L"), {"LA"})
        control = list(original.paths("K"))
        extra = sample(relation("L", "B"))
        reg.add(extra).add(extra)
        self.assertEqual(routes(reg.snapshot(ON), "L"), {"LA", "LB"})
        self.assertEqual(len(reg.versions), 3)
        self.assertEqual(list(reg.snapshot(ON).paths("K")), control)
        end = dict(a, recorded="2023-12-01T11:00:00Z", until=ON)
        reg.add(sample(end))
        current = reg.snapshot(ON)
        self.assertEqual(routes(current, "L"), {"LB"})
        self.assertEqual(original.objects, current.objects)
        self.assertEqual(list(current.paths("K")), control)
        self.assertEqual(routes(current, "A", True), set())
        self.assertEqual(routes(original, "L"), {"LA"})
