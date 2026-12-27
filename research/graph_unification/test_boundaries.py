"""Попытки опровергнуть финалистов на истории, конкуренции и границах параметров."""
import unittest
from itertools import product

from dependencies import core

from . import examples as ex
from .dynamics import Experiment, differences
from .importer import m1
from .incidence import Compact
from .model import SNAPSHOT, View, sample
from .test_transfer import FINALISTS, enumerate_reference, inputs


class Boundaries(unittest.TestCase):
    def test_calendar(self):
        # Между соседними границами на каждой оси набор фактов не меняется.
        registry = core.load()
        days = {"0001-01-01"} | {v[field] for v in registry.versions.values()
                                 for field in ("since", "until")}
        moments = ({"2000-01-01T00:00:00Z", SNAPSHOT} | {t for _, t in registry.versions}
                   | {r["retrieved"] for r in registry.refs.values()})
        self.assertEqual((len(days), len(moments)), (182, 20))
        models = [tuple(cls.load(cls(m1(registry)).dump()).records()) for cls in FINALISTS]
        # Одинаковая версия каждого утверждения на входе одного алгоритма среза.
        self.assertEqual({f.key: f for f in models[0]}, {f.key: f for f in models[1]})
        for known in sorted(moments):
            allowed = {"doc/" + k for k, r in registry.refs.items() if r["retrieved"] <= known}
            for on in sorted(days):
                old = registry.snapshot(on, known)
                g = View(models[1], on, known)
                self.assertEqual({r.uid for r in g.by_op["needs"]}, set(old.facts), (on, known))
                self.assertEqual({(s, u, k) for s, edges in g.down.items() for u, k in edges},
                                 {(s, u, k) for s, edges in old.reverse.items() for u, k in edges})
                self.assertEqual({r.uid for r in g.by_op["ref"] if r.p["role"] == "document"}, allowed)
                if known < SNAPSHOT:
                    participants = {k for f in old.facts.values() for k in [f["source"], *f["consumers"]]}
                    self.assertEqual(participants, registry.objects.keys() & g.rows.keys())
                    self.assertTrue(all("label" not in g.rows[k].p for k in participants))
                for u in old.forward:
                    self.assertEqual(g.upstream(u), {p.nodes[-1] for p in old.paths(u)})
                for s in old.reverse:
                    self.assertEqual({v for _, v, _ in g.walk(s, reverse=True)},
                                     {p.nodes[-1] for p in old.paths(s, reverse=True)})
                for uid, original in old.facts.items():
                    self.assertEqual(g.rows[uid].p["evidence"],
                                     {"doc/" + k: v for k, v in original["evidence"].items()})
                    self.assertEqual(g.rows[uid].p["until"], original["until"])

    def test_competing_alternative(self):
        # B не имеет пути к p, но A может занять его резерв q.
        rows = [ex.ref("p"), ex.ref("q"), ex.pool("p", 4), ex.pool("q", 4),
                *ex.job("A", 4, 4), *ex.job("B", 4, 4),
                ex.order("direct", "A", "p", 0, 4, 0), ex.order("reserve", "A", "q", 1, 4, 0),
                ex.order("other", "B", "q", 2, 4, 0), ex.ref("event"),
                *ex.episode("stop", "event", 1, 3), ex.effect("pause", "stop", "p", 4)]
        opening = {"stock/A": 0, "stock/B": 0}
        for cls in FINALISTS:
            g = View(cls(rows).records(), ex.ON)
            self.assertNotIn("p", g.upstream("B"))
            self.assertEqual(g.trace("stop")[1], {"A"})
            experiment = Experiment(g)
            normal = experiment.run(2, opening)
            local = experiment.run(2, opening, limits={"pause": 0}, previous=normal)
            full = experiment.run(2, opening, limits={"pause": 0})
            self.assertEqual(local.rows, full.rows)
            self.assertEqual(local.allocated, set(opening))
            self.assertEqual([r.total("stock/B") for r in (normal, local)], [8, 0])
            avoided = experiment.run(2, opening, limits={"pause": 0},
                                     starts={"reserve": 3}, previous=local)
            self.assertEqual(avoided.rows, experiment.run(2, opening, limits={"pause": 0},
                                                         starts={"reserve": 3}).rows)
            self.assertEqual(avoided.total("stock/B"), 8)
            self.assertEqual(local.total("stock/B"), 0)

    def test_domain_grid(self):
        # 6 × 3 × 3 × 2 × 2 малых миров. Нулевая квота, доставка в тот же день,
        # незавершённая отгрузка и перестановка заявок проверяются совместно.
        checked = 0
        for quota, lag0, lag1, first, norm in product(range(6), range(3), range(3), range(2), (1, 2)):
            p = dict(days=3, quota=quota, stop=(2, 3), requests=(3, 2), stocks=(1, 2),
                     delays=(lag0, lag1), norms=(norm, 1), demand=(3, 2), packs=(2, 2))
            priority = (first, 1-first)
            reference = enumerate_reference(p, priority)
            facts, opening = inputs(p, priority)
            for cls in FINALISTS:
                engine = Experiment(View(cls(reversed(facts)).records(), ex.ON))
                run = engine.run(p["days"], opening)
                for i, expected in enumerate(reference):
                    observed = [(sum(row.sent.values()), row.received, row.output, row.closing, row.transit)
                                for row in run.rows["stock/" + str(i)]]
                    self.assertEqual(observed, expected, (cls.name, priority, p))
            checked += 1
        self.assertEqual(checked, 216)

    def test_identity(self):
        # Тождество физической квоты должно быть задано, одинаковых подписей недостаточно.
        common = [ex.ref("x").revise(label="партия"), ex.pool("x", 4), *ex.job("buyer", 8, 8),
                  ex.order("a", "buyer", "x", 0, 4, 0)]
        separate = [ex.ref("y").revise(label="партия"), ex.pool("y", 4)]
        for pool, claims, expected in [("x", [], 4), ("y", separate, 8)]:
            data = [*common, *claims, ex.order("b", "buyer", pool, 1, 4, 0)]
            run = Experiment(View(Compact(data).records(), ex.ON)).run(1, {"stock/buyer": 0})
            self.assertEqual(run.total("stock/buyer"), expected)
        with self.assertRaises(ValueError):
            Experiment(View([*common, ex.pool("x", 4).revise(quota=5)], ex.ON))

    def test_cycles_and_ambiguity(self):
        base = [ex.ref(k) for k in ("a", "b", "x", "y")]
        rows = [*base, ex.pool("x", 3), ex.pool("y", 3), *ex.job("buyer", 1, 1),
                ex.order("buy", "buyer", "a", 0, 1, 1)]
        for extra in ([ex.needs("1", "a", "b"), ex.needs("2", "b", "a")],
                      [ex.needs("1", "a", "x"), ex.needs("2", "a", "y")]):
            g = View(Compact(rows + extra).records(), ex.ON)
            self.assertIsNone(Experiment(g).run(3, {"stock/buyer": 0}).total("stock/buyer"))
        # Цикл в вычислении уровня без совместного решения запрещён.
        values = [ex.value(k, "a", "шт", "instant") for k in ("s", "u", "v")]
        cyclic = [sample("m", "difference", a="v", b="s", out="u"),
                  sample("n", "difference", a="u", b="s", out="v")]
        with self.assertRaisesRegex(ValueError, "Цикл"):
            differences(View(base + values + cyclic, ex.ON), {"s": 1})

    def test_scale(self):
        from .scale import measure
        for size, width in ((100, 10), (1000, 10), (1000, 1000)):
            self.assertEqual(measure(size, width, repeats=1)[:2], (size, width))
