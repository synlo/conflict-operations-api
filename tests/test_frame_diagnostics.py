import unittest

from coapi.framework.frame_diagnostics import phase_rates, pressure_intervals


class Timings(unittest.TestCase):
    def test_boundary_replay_and_intersection(self):
        samples = [dict(second=t, fps=f) for t, f in [(0, 98), (10, 42), (20, 60)]]
        events = [dict(second=t, kind=k, sequence=i) for i, (t, k) in enumerate(
            [(9.8, "timeout"), (10, "timeout"), (9.9, "replication")])]
        r = pressure_intervals(samples, [*reversed(events), events[0]])
        self.assertEqual((r["timeouts"], r["overlaps"], r["timeoutBelow45"]), (2, 1, 1))
        self.assertEqual((r["intervals"], r["median"], r["below60"]), (2, 51, 1))
        self.assertFalse(r["causeProved"])
        with self.assertRaises(ValueError):
            pressure_intervals(samples, [events[0], dict(events[0], second=9)])

    def test_missing_interval_is_unknown(self):
        r = pressure_intervals([dict(second=t, fps=90) for t in (0, 20)],
                               [dict(second=5, sequence=1, kind="timeout")])
        self.assertEqual((r["gaps"], r["unpaired"], r["p10"]), (1, 1, None))

    def test_malformed_and_duplicate_samples(self):
        for field in (dict(fps=float("inf")), dict(extra=1), dict(second=True), {}):
            row = dict(second=10, fps=30)
            with self.assertRaises(ValueError):
                pressure_intervals([row, dict(row, **field)], [])

    def test_weighted_not_average_of_percentages(self):
        a = dict(phase="gm", end=10, platform="unknown", frames=10, slow=3, severe=2, worst=410)
        b = dict(a, frames=990, slow=0, severe=0, worst=40)
        windows = phase_rates([a, b, dict(a, platform="ps5"), dict(a, end=15)])
        self.assertEqual(len(windows), 3)
        cohort, = [r for r in windows if r["reports"] == 2]
        self.assertEqual((cohort["slowPer1000"], cohort["severePer1000"], cohort["worst"]), (3, 2, 410))
        for field in (dict(worst=20), dict(frames=0), dict(name="x"), dict(platform="guess")):
            with self.assertRaises(ValueError):
                phase_rates([dict(a, **field)])
