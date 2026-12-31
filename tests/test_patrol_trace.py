import json
from pathlib import Path
import subprocess
import sys
import unittest

from examples.patrol_trace import Event, summarize


class PatrolTrace(unittest.TestCase):
    def test_offline_walkthrough(self):
        run = subprocess.run(
            [sys.executable, "-B", "-m", "examples.patrol_trace"],
            cwd=Path(__file__).resolve().parents[1], capture_output=True,
            check=True, text=True, timeout=15,
        )
        report = json.loads(run.stdout)
        self.assertEqual(report["schema"], "coapi.patrol-trace/v1")
        self.assertIs(report["synthetic"], True)
        self.assertIs(report["releaseEvidence"], False)
        cases = report["cases"]
        partial = cases["partial"]
        self.assertEqual(partial["status"], "incomplete")
        self.assertEqual((partial["globalDeferred"], partial["trackedDeferred"]), (2, 0))
        self.assertEqual((partial["nearbySpawns"], partial["matched"]), (2, 1))
        self.assertEqual(partial["unmatched"], [{"site": "Quarry", "generation": 2}])
        self.assertEqual(cases["complete"]["status"], "matched")
        self.assertEqual(cases["complete"]["matched"], 2)
        self.assertEqual(cases["complete"]["unmatched"], [])
        self.assertEqual(cases["disabled"]["status"], "inconclusive")

    def test_repeated_observations_count_one_patrol(self):
        first = Event(1, "Mill", 1, "defer")
        retry = Event(2, "Mill", 1, "defer", tracked=True)
        spawn = Event(3, "Mill", 1, "spawn-near")
        result = summarize([first, retry, retry, spawn, spawn, first])
        self.assertEqual((result["globalDeferred"], result["trackedDeferred"]), (1, 1))
        self.assertEqual((result["nearbySpawns"], result["matched"]), (1, 1))

    def test_only_a_later_nearby_spawn_of_the_same_patrol_counts(self):
        defer = Event(2, "Mill", 1, "defer")
        near = Event(3, "Mill", 1, "spawn-near")
        for rows in (
            [defer],
            [defer, Event(3, "Pier", 1, "spawn-near")],
            [defer, Event(3, "Mill", 2, "spawn-near")],
            [defer, Event(3, "Mill", 1, "spawn-far")],
            [defer, near, Event(4, "Mill", 1, "spawn-far")],
            [defer, Event(2, "Mill", 1, "spawn-near")],
            [Event(1, "Mill", 1, "spawn-near"), defer, near],
            [defer, near, Event(4, "Mill", 1, "defer")],
        ):
            with self.subTest(rows=rows):
                result = summarize(rows)
                self.assertEqual(result["matched"], 0)
                self.assertEqual(result["status"], "incomplete")

    def test_replacement_cannot_close_an_earlier_generation(self):
        result = summarize([
            Event(1, "Mill", 1, "defer"),
            Event(2, "Mill", 2, "defer"),
            Event(3, "Mill", 2, "spawn-near"),
            Event(4, "Mill", 2, "spawn-near"),
        ])
        self.assertEqual(result["matched"], 1)
        self.assertEqual(result["unmatched"], [{"site": "Mill", "generation": 1}])

    def test_no_deferrals_cannot_demonstrate_recovery(self):
        self.assertEqual(summarize([])["status"], "inconclusive")
        self.assertEqual(summarize([Event(1, "Mill", 1, "spawn-near")])["status"],
                         "inconclusive")

    def test_reject_incomplete_identity_and_invalid_order(self):
        defer = Event(2, "Mill", 1, "defer")
        for rows in ([Event(1, "", 1, "defer")], [Event(1, "Mill", None, "defer")],
                     [defer, Event(1, "Mill", 1, "spawn-near")]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                summarize(rows)
