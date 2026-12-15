from pathlib import Path
from unittest import TestCase
import json
import tomllib
from coapi.brain.consultation import SCHEMAS

ROOT = Path(__file__).resolve().parents[1]


class ReleaseDocs(TestCase):
    def test_paths_and_version(self):
        spec = json.loads((ROOT / "docs/openapi.json").read_text())
        version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
        self.assertEqual(spec["info"]["version"], version)
        self.assertEqual(set(spec["paths"]), {"/v1/"+k for k in set(SCHEMAS) | {"imports"}})
        for route, verbs in spec["paths"].items():
            op = verbs["get" if route.endswith("/status") else "post"]
            key = "importKey" if route.endswith("/imports") else "queryKey"
            self.assertEqual(op["security"], [{key: []}])
            if "post" in verbs:
                self.assertTrue(op["requestBody"]["required"])
