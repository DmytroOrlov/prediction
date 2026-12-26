"""X-006. Независимые контрольные числа и границы сценария."""
import csv
import unittest

from .core import DATA, kits, load
from .m2 import (CUTOFF, OUTAGE, REPORTS, billingham_routes, closures, examples,
                 simulate, transfer_options)
from .scenario import allocate, receipts_by


class MathematicalArchitecture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = load()
        cls.history = cls.registry.snapshot("2021-11-03", CUTOFF)
        cls.routes = billingham_routes(cls.history)
        cls.results = examples()

    def test_catalog_and_reports(self):
        # Привязка проверяется по первичным ID. В расчёт параметры Link не поступают.
        graph = DATA.parents[1] / "graph/data"
        with (graph / "nodes.csv").open(encoding="utf-8-sig", newline="") as stream:
            nodes = {r["Event_ID"]: r["Node_Kind"] for r in csv.DictReader(stream)
                     if r["Event_ID"] in ("E0581", "E2130")}
        self.assertEqual(nodes, {"E0581": "PRIMARY_EVENT", "E2130": "METRIC_CHANGE"})
        with (graph / "edges.csv").open(encoding="utf-8-sig", newline="") as stream:
            link = next(r for r in csv.DictReader(stream) if r["Link_ID"] == "L01161")
        self.assertEqual((link["From_Event_ID"], link["To_Event_ID"], link["Execution_Status"]),
                         ("E0581", "E2130", "HYPOTHESIS_ONLY"))
        self.assertEqual(closures(REPORTS, {}), set())
        one = closures(REPORTS[:1], OUTAGE)
        self.assertEqual(one, {("CF-CO2", d) for d in (2, 3, 4)})
        self.assertEqual(one, closures(REPORTS, OUTAGE))
        with self.assertRaises(ValueError):
            closures([("news", "strike", "E5870")], OUTAGE)

    def test_unknown_is_not_ended(self):
        self.assertEqual(self.routes, {"NIP-UK": "CF-CO2", "NIP-RES": "CF-CO2"})
        self.assertEqual(transfer_options(self.history), (True,))
        early = self.registry.snapshot("2021-11-03", "2021-11-03T23:59:59Z")
        now = self.registry.snapshot("2026-12-26", CUTOFF)
        for snapshot in (early, now):
            self.assertFalse(snapshot.facts)
            self.assertEqual(transfer_options(snapshot), (False, True))
            with self.assertRaises(ValueError):
                billingham_routes(snapshot)
        self.assertEqual(transfer_options(now, ended=True), (False,))
        with self.assertRaises(ValueError):
            transfer_options(self.history, ended=True)
        self.assertNotIn("B093", self.registry.snapshot("2021-11-04", CUTOFF).facts)
        self.assertEqual([sum(r.output for r in self.results[k])
                          for k in ("Без B093", "B093 без передачи", "B093 с передачей")],
                         [48, 48, 70])

    def test_balance_and_repeatability(self):
        self.assertEqual(self.results, examples())
        for name, days in self.results.items():
            stock, transit = days[0].opening, 0
            for r in days:
                with self.subTest(case=name, day=r.day):
                    self.assertEqual(r.opening, stock)
                    self.assertLessEqual(r.received, transit)
                    self.assertLessEqual(r.other + r.direct, r.quota)
                    self.assertLessEqual(r.output, r.capacity)
                    self.assertEqual(r.output + r.unmet, 10)
                    self.assertEqual(r.used, 2 * r.output)
                    stock += r.received - r.used
                    transit += r.direct + r.reserve - r.received
                    self.assertEqual((r.closing, r.transit), (stock, transit))
                    self.assertGreaterEqual(min(stock, transit, r.output, r.unmet), 0)

    def test_hand_calculation_and_delay(self):
        rows = self.results["Независимый"]
        self.assertEqual([r.received for r in rows], [0, 20, 12, 12, 12, 20, 20])
        self.assertEqual([r.output for r in rows], [10, 10, 8, 6, 6, 10, 10])
        self.assertEqual([r.closing for r in rows], [4, 4, 0, 0, 0, 0, 0])
        late = self.results["Резерв через двое суток"]
        self.assertEqual([r.received for r in late], [0, 20, 0, 12, 12, 32, 20])
        self.assertEqual((late[2].transit, late[2].output, late[-1].closing), (24, 2, 12))
        self.assertEqual(sum(r.output for r in late), 54)

    def test_shared_quota_and_priority(self):
        self.assertEqual(self.results["Остановка"], self.results["Общий резерв"])
        for pool, other, direct, reserve in [(24, 4, 12, 8), (19, 4, 12, 3), (3, 3, 0, 0)]:
            row = simulate(self.routes, pool=pool, direct_limit=12, backup="NIP-RES")[0]
            self.assertEqual((row.other, row.direct, row.reserve), (other, direct, reserve))
            self.assertEqual(row.other + row.direct + row.reserve, pool)

    def test_active_slack_and_joint_limits(self):
        totals = {k: sum(r.output for r in rows) for k, rows in self.results.items()}
        for name, expected in [("Норма", 70), ("Остановка", 42), ("Независимый", 60),
                               ("Больше мощности", 42), ("Запас 44", 52), ("Резерв 20", 70),
                               ("Линия и тара по 8", 56), ("Только линия до 10", 56),
                               ("Только тара до 10", 56), ("Обе до 10", 70)]:
            self.assertEqual(totals[name], expected, name)
        for params in ({"opening": -1}, {"backup_delay": 0}, {"backup_limit": None},
                       {"packs": 1.5}, {"pool": True}, {"backup": "unknown"}):
            with self.assertRaises(ValueError):
                simulate(self.routes, **params)

    def test_electronics(self):
        # После исчерпания запаса R-003. Два продавца, один пул F, позже приходит H.
        supply = allocate(80, [("A", 60), ("B", 40)])
        lots = [(11, "F-A", "чип", supply["A"]), (11, "F-B", "чип", supply["B"]),
                (12, "H", "чип", 20), (12, "F", "чип", 80)]
        used = 0
        for day, expected in [(11, 80), (12, 90)]:
            stock = receipts_by(day, lots)["чип"] - used
            output = kits(100, {"чип": 1, "экран": 1}, {"чип": stock, "экран": 90})
            self.assertEqual(output, expected)
            used += output
        self.assertEqual(stock - output, 10)
