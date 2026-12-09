import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/nature-browser-reader/scripts"))
import render_reader


class InnovationTests(unittest.TestCase):
    def setUp(self):
        load = lambda name: json.loads((ROOT / "demo" / name).read_text(encoding="utf8"))
        self.guide = load("guide.json")
        self.blocks = {b["id"]: b for b in load("source_map.json")["blocks"]}

    def test_demo_and_legacy(self):
        related = render_reader.related_data(self.guide, self.blocks)
        self.assertGreaterEqual(len(related["innovation"]["ideas"]), 3)
        del self.guide["related"]["innovation"]
        self.assertIsNone(render_reader.related_data(self.guide, self.blocks)["innovation"])

    def test_reject_untraceable_or_incomplete_idea(self):
        row = self.guide["related"]["innovation"]["ideas"][0]
        for key, invalid in [("reference", "unknown"), ("sources", ["missing"]), ("test", "")]:
            with self.subTest(key=key):
                old, row[key] = row[key], invalid
                with self.assertRaises(ValueError):
                    render_reader.related_data(self.guide, self.blocks)
                row[key] = old
