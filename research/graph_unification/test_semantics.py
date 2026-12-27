"""Минимальные контрпримеры и проверяемые размеры схем. Новых механизмов в G не вводят."""
import json
import unittest
from fractions import Fraction
from itertools import combinations

from dependencies.scenario import EXAMPLE
from . import examples as ex
from .dynamics import Experiment
from .incidence import Compact
from .model import BLOCKED, HYPOTHESIS, SIGNATURES, WITH_RESULT, View, sample
from .test_trials import source


def partition_total(amounts, parts):
    """Математический контроль на листьях одной единицы и одного периода."""
    used = set()
    for part in parts:
        if used.intersection(part):
            raise ValueError("Повторная доля")
        used.update(part)
    if used != amounts.keys():
        raise ValueError("Неполное разбиение")
    return sum(amounts[key] for key in used)


class Semantics(unittest.TestCase):
    def test_group_not_clique(self):
        def pairs(groups):
            return {pair for g in groups for pair in combinations(g, 2)}
        self.assertEqual(len(pairs([range(8)])), 28)
        a, b = ["xyz"], ["xy", "yz", "xz"]
        self.assertEqual(pairs(a), pairs(b))
        for groups, together in ((a, True), (b, False)):
            rows = [ex.ref(v).revise(groups=[g for g in groups if v in g]) for v in "xyz"]
            view = View(Compact(rows).records(), ex.ON)
            self.assertEqual(any(len(m) == 3 for m in view.members.values()), together)

    def test_partition(self):
        leaves = {"warehouse-A": 4, "warehouse-B": 7, "on-road": 2}
        all_parts = set(leaves)
        self.assertEqual(partition_total(leaves, [all_parts]), 13)
        self.assertEqual(partition_total(leaves, [{"warehouse-A", "warehouse-B"}, {"on-road"}]), 13)
        with self.assertRaises(ValueError):
            partition_total(leaves, [all_parts, {"warehouse-B"}])
        with self.assertRaises(ValueError):
            partition_total(leaves, [{"warehouse-B"}])

    def test_units_and_joint_yield(self):
        # За четверть суток при 8 единицах/сутки доступно только две.
        rate, duration = 8, Fraction(1, 4)
        self.assertEqual(rate * duration, 2)
        # 6 кг сырья и 2 кВт·ч, на один запуск 2 кг и 1 кВт·ч.
        launches = min(6 // 2, 2 // 1)
        main, byproduct = Fraction(3, 2) * launches, Fraction(1, 2) * launches
        self.assertEqual((main, byproduct, 6 - launches * 2), (3, 1, 2))
        self.assertEqual(main + byproduct, 2 * launches)
        # 6 штук заменителя с выходом 1/2, но допуск лишь на два эквивалента.
        alternative = min(6 * Fraction(1, 2), 2)
        self.assertEqual(4 + alternative, 6)
        self.assertEqual(6 - 2 * alternative, 2)

    def test_modifier_requires_target(self):
        def edge(uid, condition):
            return sample(uid, "cause", x="x", y="y").revise(
                condition=condition, status=HYPOTHESIS, policy=BLOCKED)
        base = [ex.ref(k) for k in ("x", "y", "s")] + [edge("m1", "договор"), edge("m2", "рынок")]
        for target in ("m1", "m2"):
            modifier = sample("k", "modify", state="s", target=target).revise(
                status=HYPOTHESIS, policy=BLOCKED)
            view = View(Compact([*base, modifier]).records(), ex.ON)
            self.assertEqual(view.links("y", "modify", "y"), {"k"})
            self.assertEqual(view.links("m1", "modify", "target"), {"k"} if target == "m1" else set())
            self.assertEqual(view.possible("x"), {"y"})
            self.assertFalse(view.possible("s"))

    def test_pending_not_scalar(self):
        fixed = [ex.ref("p"), ex.pool("p", 4), *ex.job("a", 4, 4)]
        histories = []
        for delay in (1, 2):
            rows = fixed + [ex.order("o", "a", "p", 1, 4, delay)]
            run = Experiment(View(rows, ex.ON)).run(2, {"stock/a": 0})
            histories.append(run.rows["stock/a"])
        t, u = histories
        self.assertEqual((t[0].transit, t[0].closing), (u[0].transit, u[0].closing))
        self.assertEqual((t[0].pending, u[0].pending), (((2, 4),), ((3, 4),)))
        self.assertEqual((t[1].output, u[1].output), (4, 0))

    def test_priorities_and_unknown(self):
        # При двух одновременных верхних границах применяется более строгая.
        rows = [ex.ref("p"), ex.pool("p", 10), *ex.job("a", 8, 8),
                ex.order("o", "a", "p", 1, 8, 0), ex.ref("pattern"),
                *ex.episode("e1", "pattern", 1, 3), *ex.episode("e2", "pattern", 2, 4),
                ex.effect("cap1", "e1", "p", 5), ex.effect("cap2", "e2", "p", 3)]
        for sequence in (rows, list(reversed(rows))):
            run = Experiment(View(sequence, ex.ON)).run(4, {"stock/a": 0})
            self.assertEqual([d.output for d in run.rows["stock/a"]], [5, 3, 3, 8])
        # Известная граница прототипа. Незадействованный неизвестный вход
        # даёт консервативный отказ даже при полной прямой выдаче.
        uncertain = rows + [ex.ref("unknown"), ex.order("backup", "a", "unknown", 2, 1, 0)]
        result = Experiment(View(uncertain, ex.ON)).run(4, {"stock/a": 0}, starts={"backup": 5})
        self.assertIsNone(result.total("stock/a"))

    def test_sizes(self):
        data, rows = source()
        view = View(rows, ex.ON)
        electronics, effect = ex.electronics(view, json.loads(EXAMPLE.read_text(encoding="utf-8")))
        sample_rows = [*rows, *ex.customers(), *ex.monetary(view), *ex.billingham(view),
                       *ex.strike(), *electronics, effect]
        self.assertEqual(set(SIGNATURES), {r.op for r in sample_rows})
        self.assertEqual(len(SIGNATURES), 18)
        self.assertEqual([sum(map(len, x.values())) for x in (WITH_RESULT, SIGNATURES)], [31, 30])
        self.assertEqual(len({(r.op, tuple(sorted(r.p))) for r in sample_rows}), 24)
        self.assertEqual(len({(r.op, r.p.get("role"), tuple(sorted(r.p))) for r in sample_rows}), 27)
        same = sum(1 for n in data.nodes.values() if n["Opposite_ID"] and
                   n["Metric_or_Event"] == data.nodes[n["Opposite_ID"]]["Metric_or_Event"])
        self.assertEqual(same, 12442)
