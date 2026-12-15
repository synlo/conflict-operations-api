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


class CatalogChecks(TestCase):
    def test_equal_totals_do_not_prove_matching_items(self):
        from coapi.framework.release import catalog_parity
        seen = {"base": ["Pack", "PACK"], "truck": ["pack", "bag", "extra"]}
        result = catalog_parity(dict.fromkeys(seen, ["pack", "bag"]), seen)
        self.assertFalse(result["passed"])
        self.assertEqual(result["issues"], {
            "base": {"observed": True, "missing": ["bag"], "repeated": ["pack"]},
        })

    def test_unobserved_is_distinct_from_empty(self):
        from coapi.framework.release import catalog_parity
        rows = catalog_parity({"base": ["A"], "truck": ["A"]}, {"truck": []})["issues"]
        self.assertFalse(rows["base"]["observed"])
        self.assertTrue(rows["truck"]["observed"])

    def test_separate_requirements_and_input_validation(self):
        from coapi.framework.release import catalog_parity
        contract = {"base": ["A"], "truck": ["B"]}
        self.assertTrue(catalog_parity(contract, {"base": ["a", "b"], "truck": ["b"]})["passed"])
        for items in ([], ["a", "A"], "A", [None], [" "]):
            with self.assertRaises(ValueError):
                catalog_parity({"base": items}, {})
