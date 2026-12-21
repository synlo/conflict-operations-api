import unittest
from coapi.framework.frame_compare import compare


class Comparison(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(block=n, players=34, ai=110, vehicles=130, activeVehicles=17,
                          ageSeconds=300*n, medianFps=100, p10Fps=80) for n in range(1, 7)]

    def test_lower_tail(self):
        new = [dict(r, p10Fps=72) for r in self.rows]
        result = compare(self.rows, new[::-1])
        self.assertEqual(result["status"], "review")
        self.assertEqual(result["medianDeltaPct"], {"medianFps": 0, "p10Fps": -10})

    def test_single_use_and_unmatched(self):
        self.assertEqual(compare(self.rows[:1], self.rows)["pairs"], 1)
        for key, value in (("players", 38), ("ai", 121), ("vehicles", 150), ("activeVehicles", 21), ("ageSeconds", 3700)):
            result = compare(self.rows, [dict(r, **{key: value}) for r in self.rows])
            self.assertEqual(result["status"], "insufficient")
            self.assertEqual(result["pairs"], 0)

    def test_reject_invalid(self):
        for patch in (dict(p10Fps=101), dict(players=True), dict(vehicles=8),
                      dict(extra="identity"), dict(p10Fps=float("nan")), dict(block=2)):
            with self.assertRaises(ValueError):
                compare([dict(self.rows[0], **patch)] + self.rows[1:], self.rows)
