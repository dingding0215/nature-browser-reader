import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/nature-browser-reader/scripts"))
import render_reader
import render_shelf


class FigureLibraryTests(unittest.TestCase):
    def setUp(self):
        self.demo = ROOT / "demo"
        self.source = render_reader.read_object(self.demo / "source_map.json")
        self.guide = render_reader.read_object(self.demo / "guide.json")

    def render(self):
        html = render_reader.render_reader(self.source, self.guide, self.demo)
        data = json.loads(render_shelf.DATA.search(html)[1])
        return html, {item["id"]: item for item in data["gallery"]}

    def test_sources_and_redraws_are_distinct_and_stable(self):
        html, items = self.render()
        self.assertEqual(html.count('src="data:image/png;base64,'), 1)
        self.assertEqual(items["figure-F001"]["refs"][0], "C001")
        self.assertIn("table-S013", items)
        charts = [v for v in items.values() if v["kind"] == "chart"]
        self.assertEqual(len(charts), 3)
        self.assertEqual(sum(v["refs"] == ["S014"] for v in charts), 2)
        self.guide["visuals"].reverse()
        self.assertEqual(set(items), set(self.render()[1]))

    def test_legacy_guide_and_missing_picture(self):
        self.guide.pop("visuals")
        self.assertIn("figure-F001", self.render()[1])
        self.source["figures"][0]["image_path"] = "absent.png"
        html, items = self.render()
        self.assertNotIn("figure-F001", items)
        self.assertIn("This figure could not be included", html)

    def test_design_and_chart_can_share_a_card_with_an_image(self):
        card = next(v for v in self.guide["visuals"] if v.get("chart"))
        card.update(asset="F001", design={"zh": "对齐 </script> & 边界", "en": "Align edges"})
        self.guide["visuals"] = [card]
        html, items = self.render()
        self.assertEqual(items["figure-F001"]["design"], card["design"])
        self.assertNotIn("对齐 </script>", html)
        self.assertEqual(len([i for i in items.values() if i["kind"] == "chart"]), 1)

    def test_both_entry_points_embed_library(self):
        for html in (self.render()[0], render_shelf.render([], "Shelf")):
            self.assertIn('id="figure-library-open"', html)
            self.assertIn("indexedDB.open", html)
            self.assertNotIn("@@GALLERY", html)
