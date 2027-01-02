import unittest
from .contracts import capacity, quantity


class Bounds(unittest.TestCase):
    def test_no_invented_capacity(self):
        self.assertIsNone(capacity(6, None, None))
        self.assertIsNone(capacity(None, 0, None))
        self.assertEqual(capacity(6, 0, None), 6)
        self.assertEqual(capacity(6, None, 0), 0)
        self.assertEqual(capacity(6, 1, None), 5)
        with self.assertRaisesRegex(ValueError, "free exceeds"):
            capacity(6, None, 7)

    def test_window_is_not_draught(self):
        for bad in ([6, "m"], ["1/2", "slots/day"], [True, "slots/day"]):
            with self.assertRaises(ValueError):
                quantity(bad, "slots/day")


class Pool(unittest.TestCase):
    def test_conservation_and_uncertain_priority(self):
        from .operations import allocate
        for budget in range(9):
            for a in range(8):
                for b in range(8):
                    choices = [allocate(budget, a, b, flag) for flag in (True, False)]
                    unknown = allocate(budget, a, b, None)
                    for choice in choices:
                        self.assertTrue(0 <= choice["a"] <= a and 0 <= choice["b"] <= b)
                        self.assertEqual(choice["a"] + choice["b"], min(budget, a + b))
                    for k in unknown:
                        self.assertEqual(unknown[k], choices[0][k] if choices[0][k] == choices[1][k] else None)

    def test_missing_and_dimensions(self):
        from .operations import check_units, operate
        self.assertIsNone(operate("product", {"0": 0, "1": None}, {})["result"])
        with self.assertRaisesRegex(ValueError, "units"):
            check_units("product", {"0": "USD", "1": "day"}, {"result": "USD"}, {})


class Delay(unittest.TestCase):
    @classmethod
    def make(cls, days=1):
        from .compile import extend
        from .network import Network
        data = {"facts": {}, "schema": "X009/1", "snapshot": "2026-12-26T23:59:59Z"}
        extend(data["facts"], dict(case="test", actors={"a": "A"}, question="Stock", version="1",
               context=["actor/test/a"], owner="a", place="assembly", base="plan", values={
                   k: ["part", k] for k in ("seed", "receipt", "start", "ready", "plan", "used", "end")},
               rules=[
                   {"do": "lag", "in": {"value": "end", "initial": "seed"},
                    "out": "start", "params": {"days": days}},
                   {"do": "sum", "in": ["start", "receipt"], "out": "ready"},
                   {"do": "minimum", "in": ["ready", "plan"], "out": "used"},
                   {"do": "difference", "in": ["ready", "used"], "out": "end"}]))
        return Network(data)

    def test_carry(self):
        from .runtime import execute, numbers
        net = self.make()
        request = dict(case="test", known=net.snapshot, on="2023-06-01", days=14,
                       assumptions={"seed": [200, "part"], "plan": [100, "part"], "receipt": [80, "part"]})
        result = execute(net, request)
        self.assertEqual([numbers(result, n)["used"] for n in range(14)], [100]*10 + [80]*4)
        self.assertEqual(numbers(result)["end"], 0)
        self.assertEqual(execute(net, dict(request, days=10))["days"], result["days"][:10])

    def test_no_instant_feedback(self):
        with self.assertRaisesRegex(ValueError, "cycle"):
            self.make(0)
        with self.assertRaisesRegex(ValueError, "lag contract"):
            self.make(-1)

    def test_lag_cannot_bypass_a_guard(self):
        from .network import Network
        data = self.make().data
        data["facts"]["step/test/start"]["roles"]["need"] = ["actor/test/a"]
        with self.assertRaisesRegex(ValueError, "a lag cannot"):
            Network(data)

    def test_untyped_role(self):
        from .network import Network
        data = self.make().data
        data["facts"]["value/test/start"]["roles"]["unused"] = ["actor/test/a"]
        with self.assertRaisesRegex(ValueError, "value roles"):
            Network(data)


class Issuance(unittest.TestCase):
    @staticmethod
    def model():
        from .compile import extend
        data = {"schema": "X009/1", "facts": {}, "snapshot": "2026-12-26T23:59:59Z"}
        values = {k: ["slot", k] for k in ("budget", "a", "b", "firstA", "firstB", "againA", "againB")}
        values["order"] = ["bool", "priority"]
        extend(data["facts"], dict(case="example", actors={"owner": "operator"}, owner="owner",
              question="allocation", version="1", context=["actor/example/owner"], place="port", base="day",
              values=values, rules=[{"do": "pool", "in": {"budget": "budget", "a": "a", "b": "b", "first": "order"},
                                     "out": {"a": prefix+"A", "b": prefix+"B"}} for prefix in ("first", "again")]))
        return data

    def test_one_budget_one_issue(self):
        from .network import Network
        with self.assertRaisesRegex(ValueError, "multiple issuers"):
            Network(self.model())

    def test_two_writers(self):
        from .network import Network
        data = self.model()
        data["facts"]["step/example/againA"]["roles"]["out.a"] = ["value/example/firstA"]
        with self.assertRaisesRegex(ValueError, "multiple writers"):
            Network(data)

    def test_same_pool_different_key(self):
        from .network import Network
        from copy import deepcopy
        data = self.model()
        rows = data["facts"]
        rows["value/example/alias"] = deepcopy(rows["value/example/budget"])
        rows["step/example/againA"]["roles"]["in.budget"] = ["value/example/alias"]
        with self.assertRaisesRegex(ValueError, "duplicate series"):
            Network(data)
