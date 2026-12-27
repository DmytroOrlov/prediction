"""Одинаковые вопросы к каждому варианту. Числа задаёт протокол, не результат прогона."""
import json
import unittest
from dataclasses import replace
from functools import lru_cache
from unittest.mock import patch

from dependencies import m2, scenario

from . import examples as ex
from .actors import Actors
from .incidence import Compact, Incidence, Keyed
from .audit import audit
from .dynamics import Experiment, differences
from .importer import materialize
from .model import BLOCKED, HYPOTHESIS, LINKS, SNAPSHOT, View
from .sources import inventory, read_material


@lru_cache(None)
def source():
    data = read_material()
    return data, tuple(materialize(data))


class Trial:
    @classmethod
    def setUpClass(cls):
        cls.data, source_rows = source()
        cls.saved = cls.backend(source_rows).dump()
        cls.records = tuple(cls.backend.load(cls.saved).records())
        cls.view = View(cls.records, ex.ON)

    @classmethod
    def tearDownClass(cls):
        del cls.saved, cls.records, cls.view

    def graph(self, facts, on=ex.ON, known=SNAPSHOT):
        g = self.backend.load(self.backend(facts).dump())
        return View(g.records(), on, known)

    def test_inventory(self):
        actual = inventory(self.data)
        self.assertEqual(list(map(sum, (actual["узлы"].values(), actual["связи"].values()))),
                         [15136, 15437])
        self.assertEqual(actual["по модификаторам на цель"], {2: 2000})
        self.assertEqual(actual["статус M1"], {"confirmed": 91, "candidate": 59, "narrowed": 9})
        self.assertEqual(actual["роли M1"], {"process": 100, "resource": 56})
        self.assertEqual(actual["пар M1"], [106, 106])
        self.assertEqual(actual["политика"], {BLOCKED: 15437})
        self.assertEqual(actual["вероятность или коэффициент"], 0)

    def test_audit(self):
        classified = audit(self.data, self.records)
        self.assertEqual(classified["всего версий"], len(self.records))
        self.assertEqual(classified["E"] + classified["L"], 30573)
        self.assertEqual(classified["ограничение M1"], 159)
        self.assertEqual(classified["прежняя версия M1"], 13)

    def test_recover(self):
        original = {r.key: r for r in source()[1]}
        self.assertEqual(len(original), len(self.records))
        for row in self.records:
            self.assertEqual(original[row.key], self.view.projected(row), row.uid)
        for row in self.records:
            self.assertTrue(all(k in self.view.rows for k in row.p.get("evidence", {})), row.uid)
        links = [f for f in self.records if f.op in LINKS]
        self.assertEqual(len(links), 15437)
        self.assertTrue(all((r.p["status"], r.p["policy"]) == (HYPOTHESIS, BLOCKED) for r in links))
        self.assertEqual(Experiment(self.view).jobs, {})

    def test_s1(self):
        g = self.graph(ex.monetary(self.view))
        self.assertEqual(g.links("E0001", "signal", "y"), {"L02002"})
        self.assertEqual(g.rows["L02002"].ports["x"], "E2970")
        self.assertNotIn("E0001", g.possible("E2970"))
        self.assertEqual(g.rows["L00001"].ports, {"x": "E0001", "y": "E1001"})
        self.assertEqual(g.possible("E0001"), {"E1001"})
        self.assertEqual(set(g.rows["L10001"].ports.values()), {"E0001", "E0002"})
        self.assertEqual(g.rows["L10001"].p["timing"], "SAME_WINDOW")
        self.assertEqual(g.conflicts("E0002"), {"E0001"})
        self.assertEqual(g.conflicts("E0001"), {"E0002"})
        self.assertEqual(g.rows["E0001"].p["opposite"], "E0002")
        self.assertIn("Прогноз", g.rows["E0751"].p["definition"])
        self.assertEqual(g.rows["E0951"].p["kind"], "scenario")
        self.assertEqual({e.uid for e in g.by_op["episode"]}, {"hike"})
        self.assertEqual(g.rows["check-hike"].ports["concept"], "E0001")
        self.assertEqual(g.by_op["pool"], [])
        for expected, surprise in [(25, 0), (0, 25)]:
            v = differences(g, dict(before=500, after=525, expected=expected))
            self.assertEqual((v["after"], v["delta"], v["surprise"]), (525, 25, surprise))

    def test_s2(self):
        g = self.view
        self.assertIn(("CF-CO2", "B090"), g.up["NIP-UK"])
        self.assertEqual(g.up["NIP-RES"], [("AL-UK", "B093")])
        self.assertIn(("CF-CO2", "B090"), g.up["AL-UK"])
        self.assertIn(("AL-UK", "NIP-RES", "B093"), set(g.walk("CF-CO2", reverse=True)))
        self.assertEqual(g.common("NIP-RES", "NIP-UK"), {"CF-CO2", "CF-NH3", "CF-GAS"})
        self.assertEqual(set(g.rows["B093"].p["evidence"]), {"doc/CF01", "doc/CF05"})
        self.assertIn("предложить", g.rows["B093"].p["use"])
        self.assertEqual(g.availability("B093"), (True,))
        with self.assertRaises(ValueError):
            g.availability("B093", ended=True)
        self.assertIn("не установлена", g.rows["B093"].p["check"])
        records = [r for r in self.records if r.p["origin"] == "M1"]
        early = self.graph(records, known="2021-11-03T23:59:59Z")
        self.assertEqual(early.rows, {})
        self.assertEqual(early.upstream("NIP-UK"), early.upstream("absent"))
        self.assertEqual(early.common("NIP-UK", "NIP-RES"), set())
        for on in ("2021-11-04", "2026-12-26"):
            later = self.graph(records, on)
            self.assertNotIn("B093", later.rows)
            self.assertEqual(later.availability("B093"), (False, True))
            self.assertEqual(later.availability("B093", ended=True), (False,))
        self.assertFalse(self.graph(records, "2026-12-26").up)
        registered = self.graph(records, known=g.rows["B093"].p["known"])
        self.assertIn("CF-CO2", registered.common("NIP-RES", "NIP-UK"))
        self.assertNotIn("label", registered.rows["NIP-RES"].p)
        self.assertFalse(any(r.p["known"] > registered.known for r in registered.rows.values()))
        new = self.graph(ex.switch(records, "B093", "BOC-UK"))
        self.assertEqual(new.up["NIP-RES"], [("BOC-UK", "B093")])
        self.assertIn("CF-CO2", new.upstream("NIP-RES"))
        self.assertNotIn("AL-UK", new.upstream("NIP-RES"))

    def test_correction(self):
        early, late = "2026-12-27T00:00:00Z", "2026-12-28T00:00:00Z"
        line, plant = ex.ref("line"), ex.ref("plant")
        first = ex.needs("c", "line", "plant").revise(since="2021-01-01", until="2022-01-01")
        fix = first.revise(until=ex.ON, known=late)
        rows = [line, plant, first, fix, plant.revise(label="поздняя правка", known=late)]
        before = self.graph(rows, known=early)
        self.assertEqual(before.upstream("line"), {"plant"})
        self.assertEqual(before.rows["plant"].p["label"], "plant")
        self.assertEqual(self.graph(rows, known=late).upstream("line"), set())
        self.assertEqual(self.graph(rows, known=late).rows["plant"].p["label"], "поздняя правка")
        self.assertEqual(before.rows, self.graph(reversed(rows), known=early).rows)
        self.assertEqual(self.graph([line, plant.revise(known=late), first], known=early).rows,
                         {"line": line})
        with self.assertRaises(ValueError):
            self.graph([*rows, first.revise(until="2021-02-02")])

    def test_s3(self):
        data = json.loads(scenario.EXAMPLE.read_text(encoding="utf-8"))
        rows, assumption = ex.electronics(self.view, data)
        g = self.graph(rows)
        self.assertIn("дефицит/сокращение", g.rows["E0651"].p["definition"])
        self.assertEqual(g.rows["inspect"].ports, dict(event="quake", at="F", concept="E0651"))
        self.assertEqual(g.possible("E0651"), {"E2271"})
        self.assertEqual(g.rows["L01302"].p["lag"], ["CALENDAR_MONTHS", "1.0", "6.0", "мес."])
        self.assertEqual(g.rows["L07202"].ports, dict(x="E6220", y="E0651"))
        self.assertEqual(g.links("L01302", "modify", "target"), {"L07208"})
        self.assertEqual(g.rows["L07208"].ports["state"], "E6224")
        self.assertIsNone(g.rows["E6224"].p["threshold"])
        self.assertFalse(g.possible("E6224"))
        self.assertEqual(g.rows["L13375"].p["timing"], "NEXT_EPISODE")
        self.assertEqual(g.rows["L13375"].ports, dict(x="E6221", y="E0652"))
        self.assertFalse(g.possible("E6221"))
        self.assertEqual(set(g.rows["L11109"].ports.values()), {"E2271", "E2273"})
        for key, word, direction in [("E2270", "срок", "UP"), ("E2272", "срок", "DOWN"),
                                     ("E2271", "выпуск", "DOWN"), ("E2273", "выпуск", "UP")]:
            self.assertIn(word, g.rows[key].p["definition"])
            self.assertEqual(g.rows[key].p["direction"], direction)
        self.assertEqual(g.common("A", "B"), {"F"})
        self.assertEqual(g.trace("quake"), ({"E2271"}, {"A", "B", "LINE"}))
        self.assertEqual(g.upstream("LINE"), {"A", "B", "C", "F", "H"})
        self.assertEqual({k for _, k in g.up["LINE"]}, {"T-LINE-A", "T-LINE-B", "T-LINE-C"})
        for key in ("T-LINE-A", "T-LINE-B", "T-LINE-C"):
            self.assertEqual(g.rows[key].op, "order")
        s = "stock/LINE"
        for normal, opening, start, target in [
                (True, 200, None, (1400, None, 200)), (False, 200, None, (1320, 11, 0)),
                (False, 200, 8, (1400, None, 60)), (False, 200, 13, (1360, 11, 0)),
                (False, 280, None, (1400, None, 0)), (False, 200, 11, (1400, None, 0)),
                (False, 200, 12, (1380, 11, 0))]:
            runner = Experiment(g if normal else self.graph(rows + [assumption]))
            run = runner.run(14, {s: opening}, starts={"T-LINE-C": start or 15})
            first = next((i for i, d in enumerate(run.rows[s], 1) if d.unmet), None)
            self.assertEqual((run.total(s), first, run.rows[s][-1].closing), target)
            self.assertEqual(target, scenario.r003(start, normal=normal, opening=opening))
            if first and start is None:
                self.assertEqual(first - data["scenario"]["delay"], 7)

        # Замена ровно одной позиции входа у заказа меняет и путь, и баланс.
        substitute = [replace(f, ports=dict(f.ports, via="A")) if f.uid == "T-LINE-C" else f
                      for f in [*rows, assumption]]
        through_same = self.graph(substitute)
        self.assertNotIn("H", through_same.upstream("LINE"))
        self.assertEqual(Experiment(through_same).run(14, {s: 200},
                         starts={"T-LINE-C": 8}).total(s), 1320)

    def test_s4(self):
        old = m2.examples()
        cases = [
            ("Норма", 70, 4, {}),
            ("Остановка", 42, 0, dict(stop=True)),
            ("Общий резерв", 42, 0, dict(stop=True, start=2)),
            ("Независимый", 60, 0, dict(stop=True, start=2, outside=12)),
            ("Запас 44", 52, 0, dict(stop=True, opening=44)),
            ("Резерв через двое суток", 54, 12, dict(stop=True, start=2, outside=12, delay=2)),
            (None, 54, 0, dict(stop=True, start=3, outside=12)),
            ("Резерв 20", 70, 4, dict(stop=True, start=2, outside=20)),
            ("Больше мощности", 42, 0, dict(stop=True, capacity=16)),
            ("Линия и тара по 8", 56, 32, dict(capacity=8, packs=8)),
            ("Только линия до 10", 56, 32, dict(capacity=10, packs=8)),
            ("Только тара до 10", 56, 32, dict(capacity=8, packs=10)),
            ("Обе до 10", 70, 4, dict(capacity=10, packs=10)),
            ("Без B093", 48, 0, dict(direct=12)),
            ("B093 без передачи", 48, 0, dict(direct=12, start=1, reserve=0)),
            ("B093 с передачей", 70, 4, dict(direct=12, start=1))]
        self.assertEqual(set(old), {name for name, *_ in cases if name})
        for name, total, end, opts in cases:
            with self.subTest(case=name):
                rows = ex.billingham(self.view)
                if opts.get("stop"):
                    rows.extend(ex.strike())
                if "outside" in opts:
                    rows = ex.switch(rows, "B093", "outside")
                    rows = ex.revise(rows, "limit/outside", quota=opts["outside"])
                rows = ex.revise(rows, "direct", request=opts.get("direct", 20))
                rows = ex.revise(rows, "reserve", request=opts.get("reserve", opts.get("outside", 12)),
                                 delay=opts.get("delay", 1))
                rows = ex.revise(rows, "job/drink", capacity=opts.get("capacity", 12),
                                 packs=opts.get("packs", 12))
                runner = Experiment(self.graph(rows))
                run = runner.run(7, {"stock/drink": opts.get("opening", 24)},
                                 starts={"reserve": opts.get("start", 8)})
                days = run.rows["stock/drink"]
                self.assertEqual(run.total("stock/drink"), total)
                self.assertEqual(days[-1].closing, end)
                previous = 0
                for index, d in enumerate(days):
                    self.assertEqual(d.closing + d.transit, d.opening + previous + sum(d.sent.values()) - d.used)
                    self.assertGreaterEqual(min(d.closing, d.transit, d.unmet), 0)
                    self.assertEqual(d.transit, sum(q for _, q in d.pending))
                    self.assertTrue(all(k > index + 1 and q > 0 for k, q in d.pending))
                    previous = d.transit
                    if name:
                        ref = old[name][index]
                        self.assertEqual((d.opening, d.sent["direct"], d.sent["reserve"], d.received,
                                          d.used, d.closing, d.transit, d.output, d.unmet),
                                         (ref.opening, ref.direct, ref.reserve, ref.received,
                                          ref.used, ref.closing, ref.transit, ref.output, ref.unmet))

    def test_unity(self):
        saved = self.backend(ex.billingham(self.view)).dump()
        # Даже готовый экземпляр реестра здесь не нужен. Все ответы идут из сохранённого G.
        with patch("builtins.open", side_effect=AssertionError), patch("io.open", side_effect=AssertionError):
            base = list(self.backend.load(saved).records())
            start = View(base, ex.ON)
            stock = "stock/drink"
            self.assertEqual(start.alternatives(stock), {"NIP-RES", "NIP-UK"})
            self.assertIn("CF-CO2", start.common("NIP-RES", "NIP-UK"))
            self.assertEqual(start.possible("E0581"), {"E2130"})
            self.assertEqual(start.links("L01161", "modify", "target"), {"L06647"})
            self.assertIn("готовой продукции", start.rows["E5874"].p["definition"])
            self.assertEqual(start.rows["L06647"].ports["state"], "E5874")
            rows = base + ex.strike()
            cases = [(rows, 24, True, 42), (ex.switch(rows, "B093", "outside"), 24, False, 60),
                     (rows, 44, True, 52), (rows, 24, True, 42)]
            for data, opening, common, total in cases:
                g = self.graph(data)
                self.assertEqual(bool(g.common("NIP-UK", "NIP-RES")), common)
                possible, exposed = g.trace("strike")
                self.assertEqual(possible, {"E2130"})
                self.assertIn("drink", exposed)
                self.assertEqual("NIP-RES" in exposed, common)
                self.assertEqual(Experiment(g).run(7, {stock: opening}, starts={"reserve": 2}).total(stock),
                                 total)
            for excluded, expected in [({"stop"}, 70), ({"copy"}, 42)]:
                g = self.graph([r for r in rows if r.uid not in excluded])
                self.assertEqual(Experiment(g).run(7, {stock: 24}).total(stock), expected)
            self.assertEqual(self.backend(base).dump(), saved)

    def test_s5(self):
        facts = ex.customers()
        engine = Experiment(self.graph(facts))
        opening = dict(zip(("stock/" + c for c in "ABCD"), (2, 12, 0, 0)))
        case = engine.run(3, opening)

        def totals(run):
            return [run.total(k) for k in opening]

        self.assertEqual(totals(case), [8, 18, None, 18])
        for stocks, limits, touched in [
                ({**opening, "stock/A": 12}, {}, {"stock/A"}),
                (opening, {"disruption": 8}, {"stock/A", "stock/B"})]:
            local = engine.run(3, stocks, limits=limits, previous=case)
            full = engine.run(3, stocks, limits=limits)
            self.assertEqual(local.rows, full.rows)
            self.assertEqual(local.changed, touched)
            self.assertEqual(local.allocated, touched if limits else set())
            self.assertIs(local.rows["stock/D"], case.rows["stock/D"])
            self.assertEqual(totals(local), [18, 18, None, 18])
            if limits:
                self.assertEqual([r.closing for r in local.rows["stock/B"]], [8, 4, 4])
                self.assertEqual(local.rows["stock/A"][0].sent["buy/A"] +
                                 local.rows["stock/B"][0].sent["buy/B"], 8)
        gain = Experiment(self.graph(ex.revise(facts, "job/D", plan=9))).run(3, opening)
        self.assertEqual(totals(gain), [8, 18, None, 27])
        self.assertEqual((gain.total("stock/D") - case.total("stock/D")) * 2, 18)
        self.assertEqual(case.rows, engine.run(3, opening).rows)

    def test_groups(self):
        self.assertEqual(len(self.view.members), 8379)
        self.assertEqual(sum(map(len, self.view.members.values())), 15465)
        names = ["batch", "buyer", "carrier", "process", "seller"]
        lot = ex.value("in-transit", "shipment", "кг", "memory").revise(groups=names)
        late = "2026-12-27T00:00:00Z"
        rows = [ex.ref("shipment"), lot,
                lot.revise(known=late, groups=sorted(["new-buyer", *names[:1], *names[2:]]))]
        old, new = self.graph(rows), self.graph(rows, known=late)
        self.assertEqual(set(old.members), set(names))
        self.assertEqual(set(new.members), set(names) - {"buyer"} | {"new-buyer"})
        for graph in (old, new):
            self.assertEqual(len(graph.by_op["value"]), 1)
            self.assertEqual(set.union(*graph.members.values()), {"in-transit"})
            self.assertTrue(all(v == {"in-transit"} for v in graph.members.values()))

    def test_guards(self):
        with self.assertRaises(ValueError):
            Experiment(View(ex.customers(), None))
        with self.assertRaises(ValueError):
            self.graph([ex.ref("a"), ex.needs("loop", "a", "a")])
        with self.assertRaises(ValueError):
            self.graph([ex.ref("a"), ex.ref("b"), ex.needs("f", "a", "b").revise(
                since="2026-12-30", until="2026-12-29")])
        with self.assertRaises(ValueError):
            self.graph([ex.ref("a"), ex.pool("a", 100).revise(status=HYPOTHESIS)])
        with self.assertRaises(ValueError):
            Experiment(self.graph(ex.monetary(self.view) + [ex.pool("E0001", 1)]))
        with self.assertRaises(ValueError):
            self.graph(ex.revise(ex.monetary(self.view), "unexpected", origin="4.4.1"))

        self.assertEqual(len(self.graph([ex.ref("lot"), ex.ref("lot")]).rows), 1)
        cycle = self.graph([ex.ref("a"), ex.ref("b"), ex.needs("ab", "a", "b"),
                            ex.needs("ba", "b", "a")])
        self.assertEqual(cycle.upstream("a"), {"b"})
        for mode in ("status", "policy"):
            with self.assertRaises(ValueError):
                self.graph(ex.revise(ex.monetary(self.view), "L00001", **{mode: "allow"}))
        for key, params in [("limit/fab", {"quota": -1}), ("job/A", {"norm": 0}),
                            ("buy/B", {"delay": None}), ("limit/fab", {"unit": "кг"}),
                            ("buy/B", {"rank": 0}), ("job/A", {"norm": True})]:
            with self.assertRaises(ValueError):
                Experiment(self.graph(ex.revise(ex.customers(), key, **params)))
        with self.assertRaises(ValueError):
            differences(self.graph(ex.monetary(self.view)), dict(before=1, after=2))


class TestA(Trial, unittest.TestCase):
    backend = Actors

    def test_split_edit(self):
        g = self.backend(ex.billingham(self.view))
        edge = next(row for row in g.edges["AL-UK"] if row[0] == "B090")
        edge[-1] = "outside"
        with self.assertRaisesRegex(ValueError, "Разные источники B090"):
            list(g.records())


class TestB(Trial, unittest.TestCase):
    backend = Incidence

    def test_edit_once(self):
        graph = self.backend(ex.billingham(self.view))
        record, = (r for r in graph.items if r[0] == "B090")
        record[2]["input"] = "outside"
        self.assertEqual(self.view.rows["B090"].ports["input"], "CF-CO2")
        view = View(self.backend.load(graph.dump()).records(), ex.ON)
        self.assertEqual(len(view.down["outside"]), 4)
        self.assertFalse(view.down["CF-CO2"])
        self.assertEqual(view.common("NIP-RES", "NIP-UK"), {"outside"})


class TestC(TestB):
    backend = Keyed


class TestD(TestB):
    backend = Compact

    def test_modifier_projection(self):
        links = self.view.by_op["modify"]
        self.assertEqual(len(links), 4000)
        self.assertTrue(all(set(m.ports) == {"state", "target"} for m in links))
        self.assertEqual(self.view.links("E2271", "modify", "y"), {"L07208", "L07206"})
        data = ex.fragment(self.view, ex.CHIPS)
        base = self.view.rows["L01302"]
        modifier = self.view.rows["L07208"]
        with self.assertRaisesRegex(ValueError, "Неверная цель"):
            self.backend([base, replace(modifier, ports=dict(modifier.ports, y="E2270"))])
        with self.assertRaisesRegex(ValueError, "Неоднозначный выход"):
            self.backend([base, replace(base.revise(known="2026-12-27T00:00:00Z"),
                                        ports=dict(base.ports, y="E2270"))])
        with self.assertRaisesRegex(ValueError, "Неоднозначный выход"):
            self.backend([replace(base, ports=dict(base.ports, y=["E2271", "E2270"]))])
        later = ex.revise(data, base.uid, known="2026-12-27T00:00:00Z")
        self.assertNotIn(modifier.uid, self.graph(later).rows)
        self.assertIn(modifier.uid, self.graph(later, known="2026-12-27T00:00:00Z").rows)
