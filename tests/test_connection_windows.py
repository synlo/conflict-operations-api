import unittest

from coapi.framework.connection_windows import Event, summarize


class Connections(unittest.TestCase):
    def test_distinct_slots_inclusive_bounds_and_replay(self):
        events = [Event(t, i, i, "timeout") for i, t in enumerate([90, 101, 105, 116, 120])]
        report = summarize(reversed(events + events), 120)
        self.assertEqual(report["recent_burst_seconds"], [15, 30])
        self.assertEqual(report["affected_15m"], 5)
        self.assertEqual(report["failures_15m"]["timeout"], 5)
        self.assertEqual(summarize(events, 241)["recent_burst_seconds"], [])

    def test_single_slot_cannot_create_a_cluster(self):
        rows = [Event(100, i, 777, "stalled") for i in range(6)]
        report = summarize(rows, 101)
        self.assertTrue(report["repeat_failures"])
        self.assertEqual(report["recent_burst_seconds"], [])
        self.assertNotIn("777", str(report))

    def test_return_at_deadline_and_pending_and_late(self):
        events = [Event(0, 1, 4, "system"), Event(600, 3, 4, "join"),
                  Event(2, 2, 8, "timeout"), Event(603, 4, 8, "join"),
                  Event(604, 5, 4, "stalled")]
        report = summarize(events, 604)
        self.assertEqual(report["returns_10m"], 1)
        self.assertEqual(report["return_opportunities"], 2)

    def test_gap_suppresses_return_inference(self):
        rows = [Event(60, i, i, "system") for i in range(5)]
        self.assertTrue(summarize(rows, 700)["low_return_rate"])
        report = summarize(rows, 700, coverage_gap=True)
        self.assertIsNone(report["returns_10m"])
        self.assertIsNone(report["return_opportunities"])
        self.assertFalse(report["low_return_rate"])

    def test_isolate_window_and_reject_conflicts(self):
        rows = [Event(1, 1, 3, "timeout"), Event(1301, 2, 1, "join")]
        self.assertEqual(summarize(rows, 1300)["return_opportunities"], 0)
        with self.assertRaises(ValueError):
            summarize([Event(31, 3, 4, "timeout"), Event(32, 3, 4, "join")], 60)
        with self.assertRaises(ValueError):
            summarize([Event(9, 1, True, "timeout")], 11)
