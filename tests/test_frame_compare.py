import unittest
from coapi.framework.frame_compare import compare, compare_replays


class ReplayComparison(unittest.TestCase):
    def setUp(self):
        self.base = dict(version="before", engine="v1", providers="A,B", layout="v2", orders="v3",
                         window="180-540", characters=100, seats=20, rounds=1000, movingVehicles=10,
                         vehicleShots=10, medianFps=50, p10Fps=40)
        self.new = dict(self.base, version="after", medianFps=55)

    def test_boundary(self):
        result = compare_replays(self.base, dict(self.new, characters=90, vehicleShots=11))
        self.assertEqual(result["deltaPct"], {"medianFps": 10, "p10Fps": 0})
        self.assertFalse(result["liveCapacityProved"])

    def test_no_score_for_inactive_or_unmatched_work(self):
        self.assertIsNone(compare_replays(self.base, dict(self.new, rounds=899))["deltaPct"])
        self.assertEqual(compare_replays(dict(self.base, vehicleShots=0), dict(self.new, vehicleShots=0))
                         ["unmatchedFields"], ["vehicleShots"])

    def test_no_comparison_across_inputs(self):
        for instant in (dict(providers="B,A"), dict(layout="v3"), dict(window="0-360"),
                        dict(orders="v2"), dict(engine="v3"), dict(version="before"),
                        dict(rounds=True), dict(extra="secret"), dict(p10Fps=float("nan"))):
            with self.assertRaises(ValueError):
                compare_replays(self.base, dict(self.new, **instant))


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

class PressureTests(unittest.TestCase):
    def test_alert_once_and_recover(self):
        from coapi.framework.frame_compare import sustained_pressure
        trace = [dict(second=t,players=34,fps=33 if t < 200 else 94) for t in range(0,270,10)]
        self.assertEqual(sustained_pressure(trace)["transitions"],
                         [dict(second=140,belowFps=35),dict(second=260,recovered=True)])

    def test_gap_warmup_and_no_players(self):
        from coapi.framework.frame_compare import sustained_pressure
        trace = [dict(second=t, players=0 if t == 150 else 6, fps=30) for t in [90,100,110,120,140,150,160]]
        self.assertEqual(sustained_pressure(trace),dict(transitions=[],gaps=1,openLevel=0))
        with self.assertRaises(ValueError):
            sustained_pressure(trace + trace)
        with self.assertRaises(ValueError):
            sustained_pressure([dict(trace[0], name="unwanted")])
