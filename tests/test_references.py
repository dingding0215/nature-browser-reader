import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/nature-browser-reader/scripts"))
import render_reader
import render_shelf


class ReferenceTests(unittest.TestCase):
    def setUp(self):
        self.source = render_reader.read_object(ROOT / "demo/source_map.json")
        self.source["blocks"] = [b for b in self.source["blocks"] if b["id"] not in {"H015", "R001", "R002", "R003"}]
        self.guide = render_reader.read_object(ROOT / "demo/guide.json")
        self.guide["references"] = [{"number": n, "title": f"Title {n}"} for n in range(1, 5)]
        self.block = self.source["blocks"][1]
        self.block["translation"] = "见［1，3–4］。"

    def render(self):
        html = render_reader.render_reader(self.source, self.guide)
        data = json.loads(render_shelf.DATA.search(html)[1])
        part = html.split('id="block-S002"', 1)[1].split('</section>', 1)[0]
        return part, data["references"]

    def test_numeric_groups_preserve_text_and_ignore_math(self):
        self.block["original_text"] = r"See [1, 3-4], [2] and $x[1]$ or \(a[3]\). Keep (1), [99] and m²."
        part, refs = self.render()
        self.assertEqual(part.count('data-cites="1 3 4"'), 2)
        self.assertIn('>[1, 3-4]</button>', part)
        self.assertIn('>［1，3–4］</button>', part)
        self.assertEqual(part.count('data-cites='), 3)
        self.assertIn("S002", refs["2"]["citedBy"])

    def test_glossary_preserves_math_delimiters_and_variable_names(self):
        self.source["glossary"] = [{"term":"Doppler", "translation":"多普勒"}]
        self.block["original_text"] = r"See \(\mathrm{Doppler}[1]\) and Doppler [2]."
        part, _ = self.render()
        self.assertIn(r"\(\mathrm{Doppler}[1]\)", part)
        self.assertIn('class="term"', part)
        self.assertIn('data-cites="2"', part)

    def test_export_keeps_structured_names_and_separates_legacy_volume(self):
        self.guide["references"][0].update(venue="Example · 39(1), 131–149", language="zh",
            english={"title": "Official", "venue": "Journal", "authors": [{"family": "Li", "given": "Ming"}]})
        item = self.render()[1]["1"]
        self.assertEqual((item["venue"], item["volume"], item["issue"], item["pages"]), ("Example", "39", "1", "131–149"))
        self.assertEqual(item["english"]["authors"][0]["family"], "Li")

    def test_explicit_ambiguous_marker_and_superscripts(self):
        self.block["original_text"] = "Earlier work¹,³–⁴ and another study (2). Equation (4)."
        self.guide["citation_marks"] = {"S002": {"(2)": [2]}}
        part, _ = self.render()
        self.assertIn('data-cites="1 3 4"', part)
        self.assertIn('>(2)</button>', part)
        self.assertIn('Equation (4).', part)

    def test_raw_bibliography_and_safe_links(self):
        self.guide.pop("references")
        self.block["original_text"] = "Work [8]."
        self.source["blocks"].extend([
            dict(id="H9", type="heading", order=90, original_text="References"),
            dict(id="R8", type="paragraph", order=91, original_text="[8] A. Author. Example. doi:10.1234/demo.1."),
        ])
        part, refs = self.render()
        self.assertIn('data-cites="8"', part)
        self.assertEqual(refs["8"]["doi"], "10.1234/demo.1")
        self.assertEqual(refs["8"]["source"], "R8")
        self.assertFalse(refs["8"]["summary"])
        self.guide["references"] = [{"number": 8, "links": [{"label": "unsafe", "url": "javascript:alert(1)"}]}]
        with self.assertRaisesRegex(ValueError, "URL"):
            self.render()

    def test_no_bibliography_and_duplicate_numbers(self):
        self.guide.pop("references")
        part, refs = self.render()
        self.assertFalse(refs)
        self.assertNotIn("data-cites=", part)
        self.guide["references"] = [{"number": 1}, {"number": 1}]
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.render()

    def test_combined_bibliography_block_and_excluded_interval(self):
        self.guide.pop("references")
        self.source["blocks"].append(dict(id="B", type="paragraph", order=90,
            original_text="References\n1. First entry\n2. Second entry"))
        self.block["original_text"] = "Interval [1, 2]. Studies [1–3]."
        self.guide["citation_marks"] = {"S002": {"[1, 2]": []}}
        part, refs = self.render()
        self.assertIn("Interval [1, 2].", part)
        self.assertIn('data-cites="1 2 3"', part)
        self.assertEqual(refs["2"]["raw"], "Second entry")
        self.assertNotIn("3", refs)
