"""Keep the public reading paths and web demonstrations usable offline."""
from html.parser import HTMLParser
from pathlib import Path
import re
import unittest
from urllib.parse import parse_qs, urlsplit
from xml.etree import ElementTree

from examples import field_lab, patrol_trace

ROOT = Path(__file__).resolve().parents[1]
REPO = "https://github.com/synlo/conflict-operations-api/"


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.ids, self.links, self.controls = [], [], []
        self.views, self.states = {}, []
        self.view = None
        self.depth = 0
        self.feed(text)
        self.close()

    def handle_starttag(self, tag, attrs):
        props = dict(attrs)
        for key in ("src", "href"):
            if key in props:
                self.links.append(props[key])
        if "id" in props:
            self.ids.append(props["id"])
        if "aria-controls" in props:
            self.controls.append(props["aria-controls"])
        if "data-state" in props:
            self.states.append(props["data-state"])
        if self.view and tag == "div":
            self.depth += 1
        if "data-view" in props:
            self.view = props["data-view"]
            self.views[self.view] = []

    def handle_data(self, data):
        if self.view:
            self.views[self.view].append(data)

    def handle_endtag(self, tag):
        if tag == "div" and self.view:
            if self.depth:
                self.depth -= 1
            else:
                self.view = None


class PublicGuide(unittest.TestCase):
    def test_navigation(self):
        for name in ("docs/index.html", "README.md", "docs/llms.txt"):
            source = (ROOT / name).read_text(encoding="utf-8")
            page = Page(source)
            self.assertEqual(len(page.ids), len(set(page.ids)))
            self.assertFalse(set(page.controls) - set(page.ids))
            for url in page.links + re.findall(r"\]\((https://[^)]+)\)", source):
                with self.subTest(source=name, url=url):
                    if url.startswith("#"):
                        self.assertIn(url[1:], page.ids)
                        continue
                    parsed = urlsplit(url)
                    if url.startswith(REPO + "issues/new?"):
                        template = parse_qs(parsed.query)["template"][0]
                        self.assertTrue((ROOT / ".github/ISSUE_TEMPLATE" / template).is_file())
                    if not parsed.scheme:
                        target = (ROOT / name).parent / parsed.path
                    elif url.startswith((REPO + "blob/main/", REPO + "tree/main/",
                                         "https://raw.githubusercontent.com/synlo/conflict-operations-api/main/")):
                        target = ROOT / parsed.path.split("/main/", 1)[1]
                    else:
                        continue
                    self.assertTrue(target.resolve().is_relative_to(ROOT))
                    self.assertTrue(target.exists(), target)

    def test_shared_lab_links_refer_to_selectable_cases(self):
        page = Page((ROOT / "docs/index.html").read_text(encoding="utf-8"))
        prefix = "https://synlo.github.io/conflict-operations-api/#"
        targets = set()
        for name in ("README.md", "docs/ai.md", "docs/native-testing.md", "CHANGELOG.md"):
            prose = (ROOT / name).read_text(encoding="utf-8")
            targets.update(re.findall(re.escape(prefix) + r"([a-z-]+)", prose))
        self.assertTrue({"patrol", "input"}.issubset(targets))
        self.assertFalse(targets - {"demo"} - set(page.controls))

    def test_navigation_icons_are_standalone(self):
        for name in ("play", "build", "agent", "discord"):
            svg = ElementTree.parse(ROOT / f"assets/{name}.svg")
            for element in svg.iter():
                self.assertIn(element.tag.split("}")[-1], {"svg", "title", "rect", "g", "path", "text", "circle"})
                self.assertFalse(any(key.lower().startswith("on") or key.endswith("href")
                                     for key in element.attrib))

    def test_browser_verdicts_match_offline_lab(self):
        page = Page((ROOT / "docs/index.html").read_text(encoding="utf-8"))
        self.assertCountEqual(page.states, page.views.keys())
        fps = field_lab.fps()
        expected = {
            "full": fps["status"],
            "short": fps["fivePairs"]["status"],
            "duplicate": field_lab.catalog()["duplicate"]["findings"][0]["kind"],
            "candidate": "ok" if field_lab.catalog()["candidate"]["ok"] else "review",
        }
        expected.update({key: value for key, value in field_lab.input_checks().items()
                         if key != "nextCheck"})
        for key, case in patrol_trace.sample_cases().items():
            expected["disabledAI" if key == "disabled" else key] = case["status"]
        self.assertEqual(set(page.views), set(expected))
        for name, verdict in expected.items():
            self.assertIn(verdict, page.views[name])
