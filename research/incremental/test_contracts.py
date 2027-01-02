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
