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
