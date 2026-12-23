import unittest

from coapi.framework.busy_windows import compare_windows
from coapi.framework.frame_compare import sustained_pressure


def window(index, fps=50, **extra):
    result = dict(block=index, count=30, spanSeconds=291, coverage=1, median=fps, p10=fps-10,
                  ranges=dict(players=[30,33], aiChar=[110,140], activeVehicles=[7,8], projectiles=[0,34]))
    result.update(extra)
    return result


class WorkloadChecks(unittest.TestCase):
    def test_traffic_cannot_stand_in_for_workload(self):
        for name in ("aiChar", "activeVehicles", "projectiles"):
            other = window(1)
            other["ranges"][name][1] *= 2
            self.assertEqual(compare_windows([window(1)], [other])["pairs"], 0)

    def test_incomplete_ranges_and_empty_sessions(self):
        rows = [window(1, count=29), window(2, spanSeconds=120), window(3, coverage=.92),
                window(4), window(5)]
        del rows[3]["ranges"]["projectiles"]
        rows[4]["ranges"]["players"] = [0, 0]
        result = compare_windows([window(1)], rows)
        self.assertEqual(result["incompleteOrEmpty"],5)
        self.assertIsNone(result["medianPairDeltaPct"])

    def test_requires_six_distinct_pairs(self):
        old = [window(i) for i in range(6)]
        new = [window(i, 55) for i in range(6)]
        insufficient = compare_windows(old[:-1],new)
        self.assertEqual(insufficient["pairs"],5)
        self.assertIsNone(insufficient["medianPairDeltaPct"])
        enough = compare_windows(old,new)
        self.assertEqual(enough["medianPairDeltaPct"], dict(median=10,p10=12.5))
        self.assertFalse(enough["causeProved"])

    def test_untrusted_fields_and_invalid_samples(self):
        for row in (window(1, user="example"), window(1,coverage=float("nan")),
                    window(1, p10=80), window(True), window(1,count=-1)):
            with self.assertRaises(ValueError):
                compare_windows([row],[])
        with self.assertRaises(ValueError):
            compare_windows([],[window(1),window(1)])

    def test_live_alerts_use_elapsed_time_and_demand_recovery(self):
        slow = [dict(second=t, players=30, fps=50) for t in range(120,250,10)]
        clear = [dict(second=t, players=30, fps=60) for t in range(250,320,10)]
        self.assertFalse(sustained_pressure(slow[:-1], live_alerts=True)["transitions"])
        self.assertEqual(sustained_pressure(slow+clear, live_alerts=True)["transitions"],
                         [dict(second=240, belowFps=60), dict(second=310, recovered=True)])
        self.assertFalse(sustained_pressure(slow[:4]+slow[6:], live_alerts=True)["transitions"])
