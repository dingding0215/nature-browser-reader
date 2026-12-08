import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/nature-browser-reader/scripts"))
from reading_plan import inventory, plan
from reader_library import Library
from reader_models import Model
from render_reader import render_reader
from serve_reader import translation_data, translation_models
from translate_blocks import batches, translate, decode


class ReadingWorkflow(unittest.TestCase):
    def test_plans_match_purpose_host_and_actual_levels(self):
        self.assertNotIn("正文翻译", plan("codex", "scan"))
        self.assertIn("Terra", plan("codex", "deep", figures=True))
        self.assertIn("Fable", plan("claude", "review"))
        self.assertNotIn("Astra", plan("claude", "review"))
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "models.json"
            f.write_text(json.dumps({"models":[dict(slug="custom-opus", supported_reasoning_levels=[dict(effort="medium")]),
                                               dict(id="hidden-fable", visibility="hide")]}))
            result = plan("claude", "review", "none", inventory(f), hard=True)
            self.assertIn("custom-opus · medium", result)
            self.assertNotIn("hidden-fable", result)
            self.assertNotIn("正文翻译", result)

    def test_translation_forwards_only_selected_text(self):
        self.assertEqual(translation_data(dict(text="a", target="zh", history=["secret"], attachments=["private"])),
                         dict(text="a", target="zh"))
        with self.assertRaises(ValueError):
            translation_data(dict(text="a"*6001, target="zh"))
        with patch("serve_reader.codex_events") as codex:
            translator = translation_models("codex", None, "codex", "example-luna", "low")["codex"]
            translator.answer({"text":"test"})
            self.assertEqual(codex.call_args.kwargs["model"], "example-luna")
            self.assertEqual(codex.call_args.kwargs["effort"], "low")
        with patch("serve_reader.claude_cli") as claude:
            translation_models(None, "claude", "claude-code", "sonnet", "medium")["claude-code"].answer({})
            self.assertEqual(claude.call_args.kwargs,dict(model="sonnet",effort="medium"))
        with self.assertRaises(ValueError):
            translation_models(None, None, "local", "bad", "low")

    def test_scope_existing_and_identifier_checks(self):
        src = dict(blocks=[dict(id="A",original_text="flow"),dict(id="B",original_text="keep",translation="已有"),
                           dict(id="C",original_text="skip"),dict(id="D",type="equation",original_text="x")],
                   glossary=[dict(term="flow",translation="流动"),dict(term="unrelated",translation="其他")])
        calls = []
        def answer(q):
            calls.append(q)
            yield dict(type="delta", text='{"A":"流动"}')
        translate(src, list(batches(src,{"A","B","D"})), Model("mock",answer), lambda _:None)
        self.assertEqual(calls,[dict(target="zh",passages={"A":"flow"},glossary={"flow":"流动"})])
        self.assertEqual(src["blocks"][1]["translation"],"已有")
        self.assertEqual(list(batches(src)),[{"C":"skip"}])
        with self.assertRaises(ValueError):list(batches(src,{"unknown"}))
        for bad in ('{"A":""}','{"B":"a"}','{"A":"a","A":"b"}'):
            with self.assertRaises(ValueError):decode(bad,{"A":"flow"})

    def test_mixed_chinese_source(self):
        src=dict(source_language="zh",paper=dict(title="Example"),blocks=[
            dict(id="A",original_text="有译文",translation="Paired"),
            dict(id="B",original_text="只有原文")])
        page=render_reader(src,dict(cards=[dict(title="导读",body="内容",sources=["B"])]))
        self.assertIn('lang="en">Paired</div>',page)
        self.assertIn('lang="zh-Hans">有译文</div>',page)
        self.assertIn('id="source-B" tabindex="-1">只有原文</div>',page)
        self.assertIn("1/2",page)
        self.assertNotIn("No translation for this passage yet",page)
        self.assertEqual(src["blocks"][0]["original_text"],"有译文")

    def test_archive_survives_reopen_and_does_not_resurrect_removed_items(self):
        with tempfile.TemporaryDirectory() as d:
            lib=Library(d)
            key=lib.register(ROOT/"demo/reader.html")
            self.assertTrue(lib.page(key).is_file())
            base=dict(paperKey=key,kind="figure",id="figure-F1")
            item=dict(base,value=dict(id=base["id"],paperKey=key),media="image")
            self.assertEqual(lib.request(dict(action="merge",items=[item]))["changed"],1)
            other=Library(d)
            self.assertEqual(other.request(dict(action="media",**base)),{"media":"image"})
            self.assertNotIn("media",other.request(dict(action="list"))["items"][0])
            other.request(dict(action="edit",items=[dict(base,value=None)]))
            self.assertEqual(lib.request(dict(action="merge",items=[item]))["changed"],0)
            self.assertIsNone(lib.request(dict(action="list"))["items"][0]["value"])
            with self.assertRaises(ValueError):lib.page("../outside")
            with self.assertRaises(ValueError):lib.request(dict(action="edit",items=[dict(item,paperKey="invalid")]))
            # Imported metadata must never register an executable file path.
            other.request(dict(action="merge",items=[],papers=[dict(paperKey="a"*64,paper={"path":"/tmp/other.html"})]))
            self.assertFalse(other.page("a"*64).exists())
