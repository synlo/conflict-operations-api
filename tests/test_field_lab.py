import json
from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]


def run_lab(*args):
    return subprocess.run(
        [sys.executable, "-B", "-m", "examples.field_lab", *args],
        cwd=ROOT, capture_output=True, text=True, timeout=15,
    )


class FieldLab(unittest.TestCase):
    def report(self, *args):
        run = run_lab(*args)
        self.assertEqual(run.returncode, 0, run.stderr)
        data = json.loads(run.stdout)
        self.assertEqual(data["schema"], "coapi.field-lab/v1")
        self.assertEqual(data["source"], "synthetic")
        self.assertIs(data["releaseEvidence"], False)
        return data["cases"]

    def test_walkthrough(self):
        cases = self.report()
        self.assertEqual(set(cases), {"fps", "input", "catalog"})
        for case in cases.values():
            self.assertTrue(case["nextCheck"])

        fps = cases["fps"]
        self.assertEqual((fps["pairs"], fps["status"]), (6, "review"))
        self.assertEqual(fps["medianDeltaPct"], {"medianFps": 1, "p10Fps": -10})

        self.assertEqual(fps["fivePairs"]["status"], "insufficient")
        self.assertNotIn("medianDeltaPct", fps["fivePairs"])

        controls = cases["input"]
        self.assertEqual(controls["enabled"], "verified")
        self.assertEqual(controls["disabled"], "check-availability")
        self.assertEqual(controls["missingReplication"], "check-replication")

        self.assertEqual(cases["catalog"]["duplicate"], {
            "catalogCount": 2, "ok": False,
            "findings": [{"kind": "duplicate-catalog-entry", "row": 2}],
        })
        self.assertEqual(cases["catalog"]["candidate"], {
            "catalogCount": 1, "ok": True, "findings": [],
        })

    def test_selected_case_keeps_scope_and_matches_full_run(self):
        for name, result in self.report().items():
            with self.subTest(name=name):
                self.assertEqual(self.report("--case", name), {name: result})

    def test_unknown_case_has_no_report(self):
        run = run_lab("--case", "unknown")
        self.assertEqual(run.returncode, 2)
        self.assertEqual(run.stdout, "")
