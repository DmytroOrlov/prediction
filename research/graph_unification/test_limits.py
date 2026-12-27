"""Различимость миров. Успех теста потери исключает соответствующее упрощение."""
import unittest
from dataclasses import replace
from itertools import product

from . import examples as ex
from .incidence import Compact
from .model import BLOCKED, HYPOTHESIS, View, sample, visible, SNAPSHOT
from .dynamics import Experiment
from .test_trials import source


def erase_reaction(fact):
    return replace(fact, op="transition") if fact.op in ("feedback", "cause") else fact


def infer_role(fact):
    if fact.op != "transition":
        return fact.op
    return "feedback" if fact.p["timing"] == "NEXT_EPISODE" else "cause"


class Limits(unittest.TestCase):
    def test_E(self):
        transitions = [r for r in source()[1] if r.op in ("feedback", "cause")]
        self.assertEqual(len(transitions), 6424)
        self.assertEqual(sum(infer_role(erase_reaction(r)) != r.op for r in transitions), 0)

        # Действие в следующей кампании. Реакция регулятора и прямая задержка
        # могут следовать одному расписанию при неполном знании остальных путей.
        direct = sample("edge", "cause", x="x", y="y").revise(
            status=HYPOTHESIS, policy=BLOCKED, timing="NEXT_EPISODE")
        response = replace(direct, op="feedback")
        self.assertEqual(erase_reaction(direct), erase_reaction(response))
        self.assertNotEqual(direct.op, infer_role(erase_reaction(direct)))
        for edge, expected in ((direct, set()), (response, {"edge"})):
            world = Compact([ex.ref("x"), ex.ref("y"), edge])
            g = View(world.records(), ex.ON)
            self.assertEqual(g.links("x", "feedback", "x"), expected)

    def test_F(self):
        def y(c, chips, screens, spare):
            return min(c, chips // 2, screens) + 0 * spare

        # Истинная область проверки — только указанное декартово произведение.
        domains = [range(4), range(7), range(4), range(2)]
        def support(x):
            return {i for i, d in enumerate(domains)
                    if any(y(*x[:i], v, *x[i+1:]) != y(*x) for v in d)}

        self.assertEqual(set.union(*(support(x) for x in product(*domains))), {0, 1, 2})
        self.assertEqual(y(1, 6, 3, 0), y(1, 4, 3, 0))  # есть зависимость, но запас достаточен
        self.assertNotEqual(y(3, 6, 3, 0), y(3, 4, 3, 0))
        self.assertEqual(y(2, 4, 3, 0), y(3, 4, 3, 0))  # два одновременных ограничения
        self.assertEqual(y(2, 4, 3, 0), y(2, 6, 3, 0))
        self.assertGreater(y(3, 6, 3, 0), y(2, 4, 3, 0))

        rows = [r for r in source()[1] if r.p["origin"] == "M1"]
        latest = visible(rows, SNAPSHOT)
        pairs = {(u, r.ports["input"]) for r in latest.values() if r.op == "needs"
                 for u in r.ports["user"]}
        self.assertEqual(len(pairs), 106)
        # Даже верхняя оценка по всем численным чтениям, без проверки существенности.
        numerical = [r for r in latest.values() if r.op in ("pool", "effect", "order", "job", "difference")]
        self.assertFalse(numerical)
        inferred = {(a, b) for r in numerical for a in r.refs() for b in r.refs() if a != b}
        self.assertEqual(len(pairs & inferred), 0)

        dataset = ex.billingham(View(source()[1], ex.ON))
        alternative = ex.switch(dataset, "B093", "outside")

        def numeric_projection(world):
            return Compact(r for r in world if r.op != "needs").dump()

        self.assertEqual(numeric_projection(dataset), numeric_projection(alternative))
        volumes, shared = [], []
        for facts in (dataset, alternative):
            view = View(facts, ex.ON)
            shared.append("CF-CO2" in view.common("NIP-RES", "NIP-UK"))
            volumes.append(Experiment(view).run(7, {"stock/drink": 24},
                                                starts={"reserve": 8}).total("stock/drink"))
        self.assertEqual(volumes, [70, 70])
        self.assertEqual(shared, [True, False])
