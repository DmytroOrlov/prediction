"""Приёмка рабочего фрагмента на сохранённых фактах и отдельном примере R-003."""
import tempfile
import unittest
from pathlib import Path

from .core import DATA, Registry, kits, load, read_json, references
from .legacy import r003 as legacy_audit
from .report import compare, explain
from .scenario import deadline, r003, receipts
from .test_architecture import ON, model, relation

BATCHES = DATA / "batches"


class Fragment(unittest.TestCase):
    def test_G1(self):
        reg = load()
        self.assertEqual(reg.versions, load().versions)
        self.assertEqual(set(reg.refs), {key for r in reg.versions.values() for key in r["evidence"]})
        self.assertEqual((DATA / "r003.csv").read_text(encoding="utf-8"), legacy_audit())
        self.assertNotIn("B005", reg.snapshot("2026-07-16").facts)
        part = read_json(BATCHES / "01.json")
        for field, value, reason in [
            ("source", "absent", "концы"),
            ("since", "2024-02-31", "day|date|феврал"),
            ("until", "2023-01-01", "период"),
            ("evidence", {"X": "нет источника"}, "основание"),
            ("evidence", {"AMD23": "первое", "EPYC22": "второе"}, "происхождения"),
            ("evidence", {"OECD25": "одно", "IEA26": "второе"}, "первичное"),
            ("status", "HYPOTHESIS_ONLY", "статус"),
        ]:
            with self.subTest(field=field):
                bad = read_json(BATCHES / "01.json")
                bad["records"][0][field] = value
                fresh = Registry(references())
                with self.assertRaisesRegex(ValueError, reason):
                    fresh.add(bad)
                self.assertEqual(fresh.versions, {})
                self.assertEqual(fresh.objects, {})
        part["records"].append(part["records"][0])
        with self.assertRaisesRegex(ValueError, "дубль версии"):
            Registry(references()).add(part)

    def test_G2(self):
        graph = load().snapshot(ON)
        path = ("EPYC9654P", "TSMC5", "ASML-EUV", "ZEISS-OPT")
        for reverse in (False, True):
            nodes = path[::-1] if reverse else path
            answer = explain(graph, nodes[0], reverse, detailed=True)
            for value in (" → ".join(nodes), "B001", "B002", "B003", "2023-01-01",
                          "AMD23", "AS24", "https://", graph.facts["B003"]["check"]):
                self.assertIn(value, answer)
        self.assertIn("TRUMPF-CO2", explain(graph, path[0]))
        self.assertIn("неизвестна", compare(graph, "продавец 1", "продавец 2"))
        cycle = model(relation("A", "B"), relation("B", "A")).snapshot(ON)
        for reverse in (False, True):
            self.assertEqual([p.nodes for p in cycle.paths("A", reverse)], [("A", "B")])

    def test_G3(self):
        parts = {"чип": 1, "экран": 1}
        lots = [("1", "чип", 120), ("2", "экран", 90)]
        self.assertEqual(kits(100, parts, receipts(lots + lots)), 90)
        self.assertEqual(kits(100, parts, receipts(lots + [("3", "экран", 20)])), 100)
        with self.assertRaisesRegex(ValueError, "противоречивые"):
            receipts(lots + [("2", "экран", 91)])
        self.assertIsNone(kits(100, parts, {"чип": 120}))

    def test_G4(self):
        self.assertEqual(r003(normal=True), (1400, None, 200))
        self.assertEqual(r003(), (1320, 11, 0))
        self.assertEqual(r003(8), (1400, None, 60))
        self.assertEqual(r003(13), (1360, 11, 0))
        self.assertEqual(r003(opening=280), (1400, None, 0))
        self.assertEqual(r003(11), (1400, None, 0))
        self.assertEqual(r003(12), (1380, 11, 0))
        self.assertEqual(deadline(), 7)

    def test_G5(self):
        files = sorted(BATCHES.glob("*.json"))
        first, second = files[:2]
        reg = load([first])
        prior = explain(reg.snapshot(ON), "EPYC9654P")
        reg.add(read_json(second))
        pair = load([first, second])
        self.assertEqual(reg.records(), pair.records())
        self.assertEqual(reg.objects, pair.objects)
        self.assertEqual(prior, explain(reg.snapshot(ON), "EPYC9654P"))
        with tempfile.TemporaryDirectory() as tmp:
            for path in files:
                (Path(tmp) / path.name).write_bytes(path.read_bytes())
            copies = sorted(Path(tmp).glob("*.json"))
            for path in copies[2:]:
                reg.add(read_json(path))
            rebuilt = load(copies)
            for path in copies:
                reg.add(read_json(path))
            self.assertEqual(reg.versions, rebuilt.versions)
            self.assertEqual(reg.objects, rebuilt.objects)
            for path in reversed(copies[1:]):
                path.unlink()
            restored = load(sorted(Path(tmp).glob("*.json")))
            self.assertEqual(restored.records(), load([first]).records())
            self.assertEqual(prior, explain(restored.snapshot(ON), "EPYC9654P"))
            self.assertNotIn("US-LPG", restored.objects)
