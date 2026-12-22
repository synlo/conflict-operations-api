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

class TimeoutExamples(unittest.TestCase):
    def test_match_once_without_disclosing_identity(self):
        from coapi.framework.connection_windows import summarize_timeouts
        hit = "RPL : Server L2 live connection timeout (identity=0x301)"
        end = "RPL : Server event Disconnected (identity=0x301), group=1, reason=4"
        rows = [(1, 2, hit), (1, 3, hit), (3, 4, end), (3, 5, end), (3, 6, "CHAT : " + hit)]
        self.assertEqual(summarize_timeouts(rows),
                         {"timeouts": 1, "matched_disconnects": 1, "unpaired_timeouts": 0})

    def test_old_format_isolated_boot_and_expiry(self):
        from coapi.framework.connection_windows import summarize_timeouts
        hit = "RPL : ServerImpl event: connection timeout (identity=0x2)"
        end = "RPL : ServerImpl event: disconnected (identity=0x2, group=1, reason=4)"
        self.assertEqual(summarize_timeouts([(0, 1, hit), (1, 2, end)])["matched_disconnects"], 1)
        self.assertEqual(summarize_timeouts([(0, 1, hit), (2.1, 2, end)])["unpaired_timeouts"], 1)
        self.assertEqual(summarize_timeouts([(1, 1, end)])["matched_disconnects"], 0)
        self.assertEqual(summarize_timeouts([(0, 1, hit), (1, 2, end.replace("0x2", "0x3"))])["matched_disconnects"], 0)

    def test_reject_ambiguous_streams(self):
        from coapi.framework.connection_windows import summarize_timeouts
        for record in [(1, 0, ""), (0, 2, ""), (2, 2, "CHAT\nRPL"), (float("nan"), 2, "")]:
            with self.assertRaises(ValueError):
                summarize_timeouts([(1, 1, ""), record])
