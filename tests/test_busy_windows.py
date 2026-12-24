import unittest

from coapi.framework.busy_windows import compare_windows, compare_by_population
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


class PopulationChecks(unittest.TestCase):
    def test_measure_one_boot_with_full_population_ranges(self):
        from coapi.framework.busy_windows import session_pressure
        a = self.series(3, histogram={450: 12, 600: 18})
        a[1]["ranges"]["players"] = [29, 31]
        a[2]["count"] = 29
        report = session_pressure(a)
        self.assertEqual((report["incomplete"], report["crossedOrLow"]), (1, 1))
        band = report["bands"]["30-39"]
        self.assertEqual((band["below60Pct"],band["below45Pct"]), (40., 0.))
        self.assertEqual((band["samples"],band["medianFps"],band["p10Fps"]), (30,60.,45.))
        self.assertFalse(report["causeProved"])

    def test_mixed_boot_and_malformed_counts(self):
        from coapi.framework.busy_windows import session_pressure
        a = self.series(2, histogram={500: 30})
        for change in (dict(missionAgeSeconds=0), dict(block=0), dict(histogram={500: 100000}),
                       dict(histogram={True: 30}), dict(playerId="x")):
            with self.assertRaises(ValueError):
                session_pressure([a[0],dict(a[1],**change)])

    def compare(self, a, b, scope="a"*64):
        return compare_by_population(a,b,baseline_scope="a"*64,current_scope=scope)

    def series(self, count, **kw):
        return [window(i,missionAgeSeconds=300*i,**kw) for i in range(count)]

    def test_rates_and_missing_evidence(self):
        a = self.series(6, below45=9, below60=15, severe=10, frames=1000000,
                        playerSeconds=9000, timeouts=1)
        b = self.series(6, fps=55)
        report = self.compare(a,b)
        match = report["bands"]["30-39"]["comparison"]
        self.assertFalse(report["causeProved"])
        self.assertEqual(match["baseline"]["below45Pct"], 30)
        self.assertEqual(match["baseline"]["matchedTimeoutsPer100PlayerHours"], 40)
        self.assertEqual(match["baseline"]["severePerMillionFrames"], 10)
        self.assertIsNone(match["current"]["below60Pct"])
        self.assertIsNone(match["current"]["matchedTimeoutsPer100PlayerHours"])
        self.assertEqual(match["medianPairDeltaPct"]["median"], 10)
        a[1]["frames"] = None
        self.assertIsNone(self.compare(a,b)["bands"]["30-39"]["comparison"]["baseline"]["severePerMillionFrames"])

    def test_disjoint_bands_age_and_reuse(self):
        a, b = self.series(7), self.series(7)
        a[0]["ranges"]["players"] = [29,30]
        b[0]["ranges"]["players"] = [40,41]
        b[6]["count"] = 28
        r = self.compare(a,b)
        self.assertEqual(r["mixedOrOutsideBands"],[1,0])
        self.assertEqual(r["incompleteOrEmpty"],[0,1])
        self.assertEqual(r["bands"]["30-39"]["pairs"],5)
        self.assertIsNone(r["bands"]["30-39"]["comparison"])
        self.assertEqual(r["bands"]["40-49"]["unmatchedCurrent"],1)
        self.assertEqual(self.compare(a[1:2],b[5:6])["bands"]["30-39"]["pairs"],0)

    def test_match_count_precedes_proximity(self):
        a, b = self.series(2), self.series(2)
        a[0]["ranges"]["aiChar"] = [100,140]
        b[1]["ranges"]["aiChar"] = [119,140]
        self.assertEqual(self.compare(a,b)["bands"]["30-39"]["pairs"], 2)

    def test_fails_closed(self):
        for a in [self.series(2, playerName="x"), self.series(2, below60=31),
                  self.series(2, frames=1,severe=2), self.series(289),
                  [window(1,missionAgeSeconds=30), window(2,missionAgeSeconds=50)]]:
            with self.assertRaises(ValueError):
                self.compare(a, [])
        with self.assertRaises(ValueError):
            self.compare([], [], "b"*64)
