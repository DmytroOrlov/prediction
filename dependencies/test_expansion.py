"""Длинные пути и контрольные вопросы партий расширения."""
import re
import unittest

from .core import DATA, kits, load
from .report import compare, coverage, explain
from .scenario import allocate, receipts, receipts_by, remainder

DOCS = DATA.parents[1] / "docs/dependencies"


def examples():
    paths, common = (DOCS / "PATHS.md").read_text(encoding="utf-8").split("## Общая причина")

    def rows(section):
        return [tuple(map(str.strip, line.strip("|").split("|")))
                for line in section.splitlines() if line.startswith("| ")][1:]

    return rows(paths), rows(common)


class Expansion(unittest.TestCase):
    def test_examples(self):
        registry = load()
        paths, common = examples()
        mechanisms = set()
        for sector, on, start, end, why in paths:
            graph = registry.snapshot(on)
            chains = [p for p in graph.paths(start) if p.nodes[-1] == end and len(p.facts) >= 3]
            self.assertTrue(chains, (start, end, on))
            chain = chains[0]
            self.assertNotIn(chain.facts, mechanisms)
            mechanisms.add(chain.facts)
            self.assertTrue(any(p.nodes == chain.nodes[::-1] for p in graph.paths(end, True)))
            if "Межотраслевая" in why:
                self.assertGreater(len({graph.facts[k]["sector"] for k in chain.facts}), 1)
        for on, left, right, shared, why in common:
            graph = registry.snapshot(on)
            self.assertIn(shared, graph.common(left, right))
            self.assertIn(shared, compare(graph, left, right))

    def test_dossiers(self):
        records = load().records()
        docs = (DOCS / "CASES.md").read_text(encoding="utf-8")
        ids = re.findall(r"^## (B\d+) ", docs, flags=re.MULTILINE)
        self.assertTrue(ids)
        self.assertEqual(len(ids), len(set(ids)))
        for key in ids:
            self.assertEqual(records[key]["status"], "confirmed")
        for key in re.findall(r"\b[BN]\d{3}\b", docs):
            self.assertIn(key, records)

    def test_partial_and_joint(self):
        # Синтетика. Из 20 альтернативных экранов 6 приняты для этой линии.
        stock = receipts([("A", "экран", 90), ("B1", "экран", 6),
                          ("B2", "другая спецификация", 14), ("C", "чип", 120)])
        needs = {"экран": 1, "чип": 1}
        self.assertEqual(kits(100, needs, stock), 96)
        # При двух равных дефицитах улучшение каждого по отдельности незаметно.
        for screens, chips, result in [(90, 90, 90), (100, 90, 90), (90, 100, 90), (100, 100, 100)]:
            self.assertEqual(kits(100, needs, {"экран": screens, "чип": chips}), result)

    def test_competing_buyers(self):
        # Синтетика. Ни приоритет, ни квота не приписаны двум реальным покупателям.
        orders = [("первый", 60), ("второй", 50)]
        self.assertEqual(allocate(80, orders), {"первый": 60, "второй": 20})
        self.assertEqual(allocate(80, reversed(orders)), {"второй": 50, "первый": 30})
        with self.assertRaises(ValueError):
            allocate(80, orders * 2)

    def test_in_transit(self):
        # Синтетика. Отгрузка и приёмка по одной накладной, ещё один груз в дороге.
        shipped = [(1, "A", "экран", 90), (None, "B", "экран", 20),
                   (3, "B", "экран", 20), (3, "B", "экран", 20),
                   (None, "C", "экран", 10)]
        for day, delivered, output in [(1, 90, 90), (2, 90, 90), (3, 110, 100)]:
            stock = receipts_by(day, shipped)
            self.assertEqual(stock["экран"], delivered)
            self.assertEqual(kits(100, {"экран": 1}, stock), output)

    def test_billingham(self):
        registry = load()
        graph = registry.snapshot("2021-11-03")
        answer = explain(graph, "CF-CO2", reverse=True, detailed=True)
        for expected in ("CF-CO2 → AL-UK → NIP-RES", "CF-CO2 → BOC-UK",
                         "CF-CO2 → NIP-UK", "CF01", "CF05", "CF06", "2021-11-29"):
            self.assertIn(expected, answer)
        self.assertIn("Биллингеме", compare(graph, "AL-UK", "NIP-UK"))
        self.assertNotIn("B093", registry.snapshot("2021-11-02").facts)
        self.assertNotIn("B090", registry.snapshot("2022-02-01").facts)
        earlier = "2021-11-03T23:59:59Z"
        self.assertFalse(registry.snapshot("2021-11-03", earlier).facts)
        self.assertIn("Источников 0.", coverage(registry, earlier))

    def test_tonga_repairs(self):
        registry = load()
        on = "2022-02-23"
        graph = registry.snapshot(on)
        self.assertIn("неизвестна", compare(graph, "TO-DIGI", "TO-TCC"))
        self.assertEqual([p.facts for p in graph.paths("TO-OUT")], [("B122",)])
        self.assertFalse(list(graph.paths("TO-SPEC", reverse=True)))
        # Отзыв допуска B123 не должен менять результат до записи исправления.
        prior = registry.snapshot(on, "2026-12-26T11:47:59Z")
        self.assertIn(("B122", "B123"), [p.facts for p in prior.paths("TO-OUT")])
        self.assertNotIn("B123", registry.snapshot(on, "2026-12-26T11:48:00Z").facts)
        self.assertNotIn("B122", registry.snapshot("2023-07-12").facts)

    def test_service_limits(self):
        registry = load()
        ghana = registry.snapshot("2024-03-14")
        self.assertEqual(ghana.common("GH-TEL", "GH-MTN"), ["GH-ACE"])
        self.assertNotIn("B127", ghana.facts)
        self.assertNotIn("N009", ghana.facts)
        self.assertFalse(registry.snapshot("2024-03-15").common("GH-TEL", "GH-MTN"))
        delta = registry.snapshot("2024-07-20")
        self.assertEqual([p.facts for p in delta.paths("DA-FLT")], [("B129",)])
        ireland = registry.snapshot("2026-05-20")
        self.assertEqual({p.nodes[-1] for p in ireland.paths("IE-DC")},
                         {"IE-DISP", "IE-GREEN", "IE-SITE"})
        self.assertIn("10 МВА", explain(ireland, "IE-DC"))
        self.assertFalse(list(registry.snapshot("2026-05-21").paths("IE-DC")))

    def test_trade_finance(self):
        registry = load()
        self.assertFalse(registry.snapshot("2015-04-30").common("BZ-BBL", "BZ-BBIL"))
        on = "2024-03-01"
        self.assertFalse(registry.snapshot(on, on + "T23:59:59Z").common("UA-EXIM", "UA-GAS"))
        unity = registry.snapshot(on)
        self.assertEqual({p.nodes[-1] for p in unity.paths("UA-DZ", reverse=True)},
                         {"UA-EXIM", "UA-GAS"})
        self.assertEqual({p.facts for p in unity.paths("UA-DZ", reverse=True)}, {("B142",)})
        self.assertNotIn("B145", registry.snapshot("2023-04-13").facts)
        self.assertEqual([p.facts for p in registry.snapshot("2021-03-01").paths("GS-COVER", True)],
                         [("B150",)])

    def test_milford(self):
        # B031 и N005. Целые округлённые млн м³/сутки по UK26, не прогноз.
        gross = 217 + 88 + 113 + 174
        net = remainder(gross, {"Milford": 81})
        self.assertEqual((gross, net, net - 493), (592, 511, 18))
        self.assertEqual(net + 81, gross)
        self.assertIsNone(remainder(gross, {"Milford": None}))
        with self.assertRaises(ValueError):
            remainder(81, {"вход": 81, "дубль": 81})
