"""Отделяем размеры сериализации от числа логических фактов и повторов."""
import json
import unittest

from .actors import Actors
from .incidence import Compact, Incidence, Keyed
from .test_trials import source


def depth(value):
    """Число контейнеров до самого глубокого значения, включая внешний."""
    if isinstance(value, dict):
        return 1 + max(map(depth, value.values()), default=0)
    if isinstance(value, list):
        return 1 + max(map(depth, value), default=0)
    return 0


def measure(cls, rows):
    graph = cls(rows)
    facts = list(graph.records())
    saved = graph.dump()
    ports = sum(len(v) if k == "user" else 1 for f in facts for k, v in f.ports.items())
    # Позиция input у A повторяется в каждой дуге данного подтверждения.
    if cls is Actors:
        ports += graph.counts()["edges"] - graph.counts()["headers"]
    return (len(saved.encode("utf-8")), depth(json.loads(saved)), len(facts), ports,
            len({(f.op, tuple(sorted(f.p))) for f in facts}),
            sum(len(f.p.get("evidence", {})) for f in facts),
            sum(len(f.p.get("groups", ())) for f in facts))


class Costs(unittest.TestCase):
    def test_sizes_and_logical_positions(self):
        _, rows = source()
        for cls, size, layers, positions in (
                (Actors, 34889549, 6, 36060), (Incidence, 35303379, 5, 36044),
                (Keyed, 35054026, 4, 36044), (Compact, 35006026, 4, 32044)):
            with self.subTest(version=cls.name):
                self.assertEqual(measure(cls, rows), (size, layers, 32227, positions, 14, 32571, 15465))
