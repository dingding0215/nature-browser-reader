import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/nature-browser-reader/scripts"))
import depth_plan  # noqa: E402
import render_reader  # noqa: E402


def paper():
    blocks = []
    def add(kind, text):
        n = len(blocks) + 1
        blocks.append({"id": f"S{n:04d}", "order": n, "type": kind, "original_text": text, "translation": ""})
    add("paragraph", "Ada Example, Lin Sample")
    add("heading", "1 Introduction")
    for i in range(4):
        add("paragraph", f"Intro paragraph {i} about the problem and why it matters for navigation in deep water.")
    add("heading", "2 Method")
    for i in range(4):
        add("paragraph", f"Method step {i}: the estimator uses $x_k$, $P_k$, $H$ and $R$ to update the state.")
    add("heading", "2.1 Data setup")
    add("paragraph", "We recorded 120 s of data at 10 Hz on three tracks of 2 km each.")
    add("heading", "References")
    add("paragraph", "[1] A. Author, Journal 2020.")
    return {"paper": {"title": "t"}, "blocks": blocks}


class PlanTests(unittest.TestCase):
    def test_roles_and_front_matter(self):
        secs = {s["title"]: s for s in depth_plan.sections(paper())}
        self.assertEqual(secs["1 Introduction"]["role"], "intro")
        self.assertEqual(secs["2 Method"]["role"], "method")
        self.assertEqual(secs["2.1 Data setup"]["role"], "experiment")
        self.assertEqual(secs["References"]["role"], "back")
        self.assertFalse(secs.get("（正文开头）", {"blocks": []})["blocks"])  # author line skipped

    def test_skim_costs_less_than_deep_and_never_explains_references(self):
        skim = depth_plan.make_plan(paper(), "skim", "lean", ("zh",))
        deep = depth_plan.make_plan(paper(), "deep", "deep", ("zh", "en"))
        self.assertLess(skim["estimate"]["tokens"], deep["estimate"]["tokens"] / 3)
        self.assertNotIn("S0015", deep["depth"])
        self.assertNotIn("S0001", deep["depth"])
        self.assertIn("ask", skim["depth"].values())
        self.assertEqual(set(deep["depth"].values()), {"full"})

    def test_existing_guide_is_reused(self):
        guide = {"close_read": {"S0003": {"body": {"zh": "已写"}}}}
        plan = depth_plan.make_plan(paper(), "study", guide=guide)
        self.assertIn("S0003", plan["already_written"])

    def test_focus_and_render_check(self):
        plan = depth_plan.make_plan(paper(), "skim", "lean", focus=["Method"])
        self.assertEqual({plan["depth"][f"S{n:04d}"] for n in range(8, 12)}, {"full"})
        with self.assertRaisesRegex(ValueError, "S0008"):
            render_reader.check_plan_coverage(plan, {"close_read": {}})
        guide = {"close_read": {k: {"body": "x", "analogy": "y"} for k in plan["depth"]}}
        render_reader.check_plan_coverage(plan, guide)

    def test_packs_contain_only_planned_passages_and_merge_back(self):
        source = paper()
        plan = depth_plan.make_plan(source, "skim", "lean")
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "packs"
            packs = depth_plan.write_packs(source, plan, folder)
            text = "".join(p.read_text(encoding="utf-8") for p in folder.glob("*.md"))
            wanted = [k for k, v in plan["depth"].items() if v != "ask"]
            for key in wanted:
                self.assertIn(f"## {key} [", text)
            self.assertEqual(sum(c for _n, c, _t in packs), len(wanted))
            (folder / "answer.json").write_text(json.dumps({k: {"body": {"zh": "讲解"}} for k in wanted}), encoding="utf-8")
            guide = Path(tmp) / "guide.json"
            added, problems = depth_plan.merge(folder, guide, plan)
            self.assertEqual((added, problems), (len(wanted), []))

    def test_intake_fits_a_question_tool(self):
        for q in depth_plan.INTAKE["questions"]:
            self.assertLessEqual(len(q["header"]), 12)
            self.assertTrue(2 <= len(q["options"]) <= 4)
            self.assertTrue(q["question"].endswith("？"))


if __name__ == "__main__":
    unittest.main()
