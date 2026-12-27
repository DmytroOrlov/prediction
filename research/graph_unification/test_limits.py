"""Различимость миров. Успех теста потери исключает соответствующее упрощение."""
import unittest
from dataclasses import replace

from . import examples as ex
from .incidence import Compact
from .model import BLOCKED, HYPOTHESIS, View, sample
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
