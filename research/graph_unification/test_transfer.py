"""S6. Первое раскрытие после фиксации 24ab737. Все повторения — регрессионные."""
import json
import unittest
from datetime import datetime, timedelta
from itertools import product

from dependencies import core

from . import examples as ex
from .actors import Actors
from .dynamics import Experiment
from .importer import m1
from .incidence import Compact
from .model import SNAPSHOT, View
from .reserve import reserved_inputs

FINALISTS = Actors, Compact


def selected(registry):
    batch = core.read_json(core.DATA / "batches/11.json")
    ids = {r["id"] for r in batch["records"]}
    facts = registry.records()
    _, key = max((len(facts[k]["consumers"]), k) for k in ids if facts[k]["status"] == "confirmed")
    registered = min(t for uid, t in registry.versions if uid == key)
    before = datetime.strptime(registered, "%Y-%m-%dT%H:%M:%SZ") - timedelta(seconds=1)
    return facts[key], before.strftime("%Y-%m-%dT%H:%M:%SZ")


def enumerate_reference(p, priority):
    """Перебор независим от G. Только ограничения на префиксы, без суточной рекурсии."""
    times = range(1, p["days"] + 1)
    offers = list(product(*(range(n + 1) for n in p["requests"])))
    closed = range(*p["stop"])
    shipments = []
    for t in times:
        quota = 0 if t in closed else p["quota"]
        shipments.append(max((x for x in offers if sum(x) <= quota),
                             key=lambda x: tuple(x[i] for i in priority)))
    expected = []
    for i, initial in enumerate(p["stocks"]):
        lag, norm = p["delays"][i], p["norms"][i]
        sent = [x[i] for x in shipments]
        received = [sum(n for d, n in enumerate(sent, 1) if d + lag == t) for t in times]
        available = [initial + sum(received[:t]) for t in times]
        feasible = (ys for ys in product(range(p["demand"][i] + 1), repeat=p["days"])
                    if max(ys) <= p["packs"][i] and
                    all(norm * sum(ys[:t]) <= available[t-1] for t in times))
        best = max(feasible)
        expected.append([(sent[t-1], received[t-1], best[t-1],
                          available[t-1] - norm * sum(best[:t]),
                          sum(sent[:t]) - sum(received[:t])) for t in times])
    return expected


def inputs(p, priority):
    """Используем существующие конструкторы сценария. Меняются данные и порядок."""
    facts = [ex.ref("shared"), ex.pool("shared", p["quota"]),
             ex.ref("pause"), *ex.episode("event", "pause", *p["stop"]),
             ex.effect("hold", "event", "shared", 0)]
    opening = {}
    for i, amount in enumerate(p["stocks"]):
        uid = str(i)
        opening["stock/" + uid] = amount
        facts.extend(ex.job(uid, p["demand"][i], p["demand"][i], p["norms"][i],
                            packs=p["packs"][i]))
        facts.append(ex.order("buy/" + uid, uid, "shared", priority.index(i),
                              p["requests"][i], p["delays"][i]))
    return facts, opening


class Transfer(unittest.TestCase):
    def test_s6_historical(self):
        registry = core.load()
        fact, before = selected(registry)
        key, start, end = fact["id"], fact["since"], fact["until"]
        source, users = fact["source"], set(fact["consumers"])
        self.assertEqual((key, start, end, source, users),
                         ("B143", "2022-09-01", "2022-10-01", "PK-SBP", {"PK-IMC", "PK-SUZ"}))
        self.assertEqual(set(fact["evidence"]), {"PKSEP", "PKIMC", "PKSUZ", "PKDEC"})
        self.assertIn("разрешение", fact["stage"])
        self.assertIn("разные объёмы", fact["limit"])
        for backend in FINALISTS:
            records = list(backend.load(backend(m1(registry)).dump()).records())
            for day, known, active in [(start, SNAPSHOT, True), (end, SNAPSHOT, False),
                                       (start, before, False)]:
                control = registry.snapshot(day, known)
                g = View(records, day, known)
                self.assertEqual(key in control.facts, active)
                self.assertEqual(key in g.rows, active)
                self.assertEqual(g.common(*sorted(users)), set(control.common(*sorted(users))))
                self.assertEqual(g.common(*sorted(users)), {source} if active else set())
                self.assertEqual({v for _, v, _ in g.walk(source, reverse=True)},
                                 {p.nodes[-1] for p in control.paths(source, True)})
                self.assertEqual({u for u, f in g.down[source] if f == key}, users if active else set())
                if active:
                    for user in users:
                        self.assertIn((source, key), g.up[user])
                    self.assertEqual(g.rows[key].p["evidence"],
                                     {"doc/" + k: v for k, v in fact["evidence"].items()})
                    self.assertEqual(g.rows[key].p["limit"], fact["limit"])
                    self.assertFalse(Experiment(g).pools)
                elif known == before:
                    self.assertFalse({source, *users}.intersection(g.rows))
                    self.assertTrue(all(r.p["known"] <= known for r in g.rows.values()))

    def test_s6_synthetic(self):
        p = reserved_inputs()
        for priority in ((0, 1), (1, 0)):
            reference = enumerate_reference(p, priority)
            facts, opening = inputs(p, priority)
            for backend in FINALISTS:
                model = backend.load(backend(facts).dump())
                g = View(model.records(), ex.ON)
                self.assertEqual(g.common("0", "1"), {"shared"})
                run = Experiment(g).run(p["days"], opening)
                for i, expected in enumerate(reference):
                    actual = [(sum(row.sent.values()), row.received, row.output, row.closing, row.transit)
                              for row in run.rows["stock/" + str(i)]]
                    self.assertEqual(actual, expected, (backend.name, priority, i))


if __name__ == "__main__":
    params = reserved_inputs()
    for order in ((0, 1), (1, 0)):
        print(order, json.dumps(enumerate_reference(params, order)))
    unittest.main()
