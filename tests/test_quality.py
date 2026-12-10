import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/nature-browser-reader/scripts"))
import manuscript_check  # noqa: E402
import render_reader  # noqa: E402


def load(name):
    return json.loads((ROOT / "demo" / name).read_text(encoding="utf-8-sig"))


def check(quality, blocks):
    return manuscript_check.validate(quality, blocks, render_reader.evidence, render_reader.localized, render_reader.objects)


class QualityTests(unittest.TestCase):
    def setUp(self):
        self.source = load("source_map.json")
        self.guide = load("guide.json")
        self.blocks = render_reader.source_blocks(self.source)
        self.blocks.update({e["id"]: {"id": e["id"], "type": "equation", "original_text": e["latex"], "translation": ""}
                            for e in self.source.get("equations", [])})

    def test_demo_review_covers_all_five_rules_in_order(self):
        result = check(self.guide["quality"], self.blocks)
        self.assertEqual([r["rule"] for r in result["rules"]], list(manuscript_check.RULES))
        self.assertEqual({r["rule"]: r["status"] for r in result["rules"]},
                         {"story": "partial", "thread": "partial", "simplicity": "pass", "evidence": "fail", "readability": "pass"})
        self.assertTrue(all(not (r["method"] and r["evidence"] and r["conclusion"]) for r in result["chain"]))

    def test_old_guides_still_render(self):
        guide = copy.deepcopy(self.guide)
        del guide["quality"]
        self.assertIsNone(check(guide.get("quality"), self.blocks))
        html = render_reader.render_reader(self.source, guide)
        self.assertIn('id="quality-root"', html)
        self.assertIn('"quality": null', html)

    def test_contradictions_are_rejected(self):
        cases = {
            "missing rule": lambda q: q["rules"].pop(),
            "unknown source": lambda q: q["rules"][0]["issues"][0].update(sources=["S999"]),
            "partial without issue": lambda q: q["rules"][0].update(issues=[]),
            "issue without fix": lambda q: q["rules"][0]["issues"][0].update(fix=""),
            "thread pass with broken chain": lambda q: q["rules"][1].update(status="pass", issues=[]),
            "evidence pass with orphan": lambda q: q["rules"][3].update(status="pass", issues=[]),
            "pass with major issue": lambda q: q["rules"][2]["issues"][0].update(severity="major"),
            "chain without intro": lambda q: q["chain"][0].update(intro=[]),
        }
        for name, change in cases.items():
            with self.subTest(name):
                quality = copy.deepcopy(self.guide["quality"])
                change(quality)
                with self.assertRaises(ValueError):
                    check(quality, self.blocks)

    def test_metrics_find_uncited_figures_and_intro_order(self):
        data = manuscript_check.metrics(self.source)
        self.assertEqual({(f["kind"], f["number"]) for f in data["unmentioned_figures"]}, {("figure", "1"), ("table", "1"), ("table", "2")})
        self.assertEqual(data["intro_order"]["problem"], "S003")
        self.assertTrue(data["intro_order"]["problem_first"])
        self.assertEqual(data["abbreviations"], [])  # ROV and DVL are spelled out in S002

    def test_expansion_and_acronym_inside_parentheses(self):
        blocks = [{"id": "S1", "original_text":
                   "测速（Doppler Velocity Log, DVL）与定位 (Global Navigation Satellite System，GNSS)。另见 EKF。"}]
        self.assertEqual(manuscript_check.abbreviations(blocks, []),
                         [{"term": "EKF", "first": "S1", "later": False}])

    def test_undefined_abbreviation_and_long_sentence(self):
        source = {"blocks": [
            {"id": "S1", "type": "heading", "original_text": "1 引言"},
            {"id": "S2", "type": "paragraph", "original_text": "本文用 EKF 融合数据。" + "很长" * 50 + "。"},
            {"id": "S3", "type": "paragraph", "original_text": "扩展卡尔曼滤波（EKF）是常用方法。"},
        ]}
        data = manuscript_check.metrics(source)
        self.assertEqual(data["abbreviations"], [{"term": "EKF", "first": "S2", "later": True}])
        self.assertEqual(data["long_count"], 1)

    def test_pack_is_small_and_keeps_ids(self):
        text = manuscript_check.pack(self.source, manuscript_check.metrics(self.source))
        self.assertIn("[S003]", text)
        self.assertIn("[S013]", text)
        self.assertLess(len(text), 8000)


if __name__ == "__main__":
    unittest.main()
