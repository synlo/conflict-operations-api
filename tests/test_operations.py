from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import json
import subprocess
import sys

from coapi.framework import investigation as inv, release
from coapi.server.inspector import inspect, compare
from coapi.workbench.diagnostics import triage

ROOT = Path(__file__).resolve().parents[1]


def fixture(name):
    return json.loads((ROOT / "examples" / (name + ".json")).read_text())


class Checks(TestCase):
    def test_order(self):
        p = fixture("candidate")
        p["providers"].reverse()
        report = inspect(p)
        self.assertTrue(report["ok"])
        self.assertEqual(report["loadOrder"][0], p["providers"][1]["id"])
        self.assertTrue(report["sizeComplete"])
        self.assertEqual(report["declaredBytes"], 5120)
        self.assertTrue(compare(fixture("candidate"), p)["reordered"])

    def test_dependency(self):
        p = fixture("candidate")
        p["providers"].pop(0)
        self.assertEqual(inspect(p)["findings"][0]["kind"], "missing-dependency")
        self.assertFalse(inspect(p)["loadOrder"])
        with self.assertRaises(ValueError):
            compare(p, p)

    def test_cycle(self):
        p = fixture("candidate")
        p["providers"][0]["requires"] = [p["providers"][1]["id"]]
        self.assertIn("dependency-cycle", str(inspect(p)["findings"]))

    def test_catalog(self):
        p = fixture("duplicate")
        self.assertIn("duplicate-catalog-entry", str(inspect(p)))
        p["catalog"][0].update(path="sensitive", category="Private")
        self.assertIn("guid-path-conflict", str(inspect(p)))
        self.assertNotIn("sensitive", str(inspect(p)))

    def test_compare(self):
        before, after = fixture("baseline"), fixture("candidate")
        self.assertEqual(compare(before, after)["changed"], [after["providers"][1]["id"]])
        after["providers"][0].pop("bytes")
        self.assertFalse(inspect(after)["sizeComplete"])

    def test_bad_inputs(self):
        for v in [False, -1, "0"]:
            p = fixture("candidate")
            p["providers"][0]["bytes"] = v
            with self.assertRaises(ValueError):
                inspect(p)

    def test_workbench(self):
        data = triage(["missing dependency"], ["unhandled exception private"])
        self.assertEqual(data["cleared"], ["dependency"])
        self.assertEqual(data["new"], ["fatal"])
        self.assertNotIn("private", str(data))
        self.assertTrue(triage(["fatal"], ["fatal"])["attention"])
        self.assertFalse(triage(["cannot load resource"], [])["attention"])

    def test_seal(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "package"
            path.write_bytes(b"first")
            rev = "a"*40
            receipt = release.stamp(path, "1.0.0", rev)
            self.assertTrue(release.verify(path, receipt, "1.0.0", rev))
            self.assertFalse(release.verify(path, receipt, "1.0.1", rev))
            self.assertFalse(release.verify(path, receipt, "1.0.0", "b"*40))
            path.write_bytes(b"other")
            self.assertFalse(release.verify(path, receipt, "1.0.0", rev))
            path.write_bytes(b"")
            with self.assertRaises(ValueError):
                release.stamp(path, "1.0.0", rev)

    def test_recovery(self):
        self.assertEqual(release.recovery("a", "b", "b", True), "previous-running")
        self.assertEqual(release.recovery("a", "c", "b", True), "reconcile-installed-package")
        self.assertEqual(release.recovery("a", "a", "b", False), "review-rollback")

    def test_review(self):
        p = fixture("review")
        plan = inv.waves(**p)
        self.assertEqual([len(x) for x in plan["waves"]], [4, 1])
        rows = [dict(task=k, evidence=plan["evidence"], status="pass") for k in p["tasks"]]
        self.assertFalse(inv.reconcile(plan, rows[:-1], p["identity"])["complete"])
        rows[0]["status"] = "blocked"
        self.assertEqual(inv.reconcile(plan, rows, p["identity"])["attention"], [rows[0]["task"]])
        with self.assertRaises(ValueError):
            inv.reconcile(plan, rows+rows, p["identity"])
        with self.assertRaises(ValueError):
            inv.reconcile(plan, rows, {"build": "later"})

    def test_console(self):
        for cmd, name, code in [("inspect", "candidate", 0), ("inspect", "duplicate", 1),
                                ("review-plan", "review", 0), ("inspect", "absent", 2)]:
            run = subprocess.run([sys.executable, "-B", "-m", "coapi", cmd,
                                  "examples/" + name + ".json"], cwd=ROOT, capture_output=True)
            self.assertEqual(run.returncode, code, run.stderr)
            self.assertTrue(json.loads(run.stdout))
            self.assertNotIn(str(ROOT), run.stdout.decode())
