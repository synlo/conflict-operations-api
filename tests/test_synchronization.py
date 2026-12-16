import json
from pathlib import Path
import tomllib
import unittest

import coapi
from coapi.framework.sync import observation, repository_identity, feed_checkpoint, check_revision


class SyncTests(unittest.TestCase):
    def test_release_contract(self):
        root = Path(__file__).resolve().parents[1]
        version = coapi.__version__
        self.assertEqual(tomllib.loads((root / "pyproject.toml").read_text())["project"]["version"], version)
        self.assertEqual(json.loads((root / "docs/openapi.json").read_bytes())["info"]["version"], version)
        for name in ("README.md", "docs/index.html", "docs/roadmap.md", "CHANGELOG.md"):
            self.assertIn(version, (root / name).read_text(encoding="utf8")[:4200])

    def test_stale_observation(self):
        self.assertEqual(observation(0, 900, now=899)["status"], "HEALTHY")
        self.assertEqual(observation(0, 900, now=900)["status"], "STALE")
        self.assertEqual(observation(0, 900, now=1, reachable=False)["status"], "OFFLINE")
        self.assertEqual(observation(9, 900, now=1)["status"], "UNKNOWN")
        self.assertEqual(observation(0, 900, now=1, valid=False)["status"], "DEGRADED")
        self.assertEqual(observation(float("nan"), 900, now=1)["status"], "UNKNOWN")

    def test_identity(self):
        meta = dict(id=4, full_name="demo/project", private=False, archived=False, disabled=False)
        repository_identity(meta, 4, "demo/project")
        for changed in (dict(id=3), dict(private=True), dict(archived=True), dict(disabled=True)):
            with self.assertRaises(ValueError):
                repository_identity(dict(meta, **changed), 4, "demo/project")
        self.assertFalse(check_revision("abcd", "abcd"))
        self.assertTrue(check_revision("a"*40, "a"*40))

    def test_partial_feed(self):
        prior = {"cursors": {"events":"10","releases":"8"}}
        partial = feed_checkpoint(prior, {"gaps":["events"], "cursors":{"releases":"11"}})
        self.assertEqual(partial["cursors"], {"events":"10","releases":"11"})
        self.assertFalse(partial["current"])
        next_page = {"cursors":{"events":"12"}}
        stalled = feed_checkpoint(partial, next_page, 1)
        self.assertEqual(stalled["cursors"], partial["cursors"])
        self.assertFalse(stalled["current"])
        recovered = feed_checkpoint(stalled, next_page)
        self.assertTrue(recovered["current"])
        self.assertEqual(recovered["cursors"]["events"], "12")
        self.assertFalse(feed_checkpoint({"gaps":["events"]}, next_page)["current"])

    def test_workflow_pins(self):
        root = Path(__file__).resolve().parents[1]
        for file in (root / ".github/workflows").glob("*"):
            for line in file.read_text().splitlines():
                if "uses:" in line:
                    self.assertRegex(line, r"@[0-9a-f]{40}\s*$")
