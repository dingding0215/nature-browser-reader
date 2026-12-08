import base64
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/nature-browser-reader/scripts"))
from import_paper import extract
from reader_files import FileError, attachments, model_input, page_numbers, prepare
from render_reader import render_reader
from serve_reader import codex_input
try:
    import pymupdf
except ImportError:
    pymupdf = None


def encoded(data):
    return base64.b64encode(data).decode()


class Files(unittest.TestCase):
    def test_docx_and_chinese_csv(self):
        xml = '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">' \
              '<w:body><w:p><w:r><w:t>正文</w:t></w:r></w:p><w:tbl><w:tr><w:tc><w:p><w:r>' \
              '<w:t>数值 32</w:t></w:r></w:p></w:tc><w:tc/><w:tc><w:p><w:r><w:t>42</w:t></w:r></w:p>' \
              '</w:tc></w:tr></w:tbl></w:body></w:document>'
        buf = io.BytesIO()
        with ZipFile(buf, "w") as z:
            z.writestr("word/document.xml", xml)
        self.assertEqual(prepare(dict(name="表.docx", data=encoded(buf.getvalue())))["text"], "正文\n\n数值 32\t\t42")
        self.assertEqual(prepare(dict(name="表.csv", data=encoded("数量,32".encode("gbk"))))["text"], "数量,32")

    def test_invalid_files_and_size(self):
        for name, raw in [("../secret.txt", b"a"), ("a.docx", b"bad"), ("a.html", b"bad"), ("a.txt", b"\x00")]:
            with self.assertRaises(FileError):
                prepare(dict(name=name, data=encoded(raw)))
        large = prepare(dict(name="截取.md", data=encoded(b"x"*60001)))
        self.assertTrue(large["truncated"])
        self.assertEqual(len(large["text"]), 60000)
        for items in [[large, large], [large]*7, [{"name":"x", "images":[{"type":"image/png","data":"file:///a"}]}]]:
            with self.assertRaises(FileError):
                attachments(items)
        self.assertEqual(page_numbers("2, 1-3", 3), [2,1,3])
        with self.assertRaises(FileError):
            page_numbers("0-99", 3)

    def test_standalone_text_to_reader(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source = root / "test.md"
            source.write_text("# Temperature\n\nThe reading is stable.", encoding="utf8")
            draft = extract(source, root / "work")
            self.assertEqual(draft["blocks"][0]["type"], "heading")
            draft["blocks"][1]["translation"] = "读数稳定。"
            guide = {"cards":[{"title":"观察", "body":"读数稳定。", "sources":["S0002"]}]}
            html = render_reader(draft, guide, root / "work")
            self.assertIn("The reading is stable.", html)
            self.assertIn("读数稳定。", html)
            with self.assertRaises(ValueError):
                extract(source, root / "work")

    @unittest.skipUnless(pymupdf, "optional PyMuPDF")
    def test_pdf_page_selection_scan_and_model_images(self):
        with pymupdf.open() as doc:
            doc.new_page().insert_text((50,50),"First page")
            doc.new_page().draw_circle((50,50),30)
            raw = doc.tobytes()
        item = dict(name="test.pdf", data=encoded(raw))
        text = prepare(item)
        self.assertIn("[p. 1]", text["text"])
        self.assertEqual(text["emptyPages"], [2])
        with self.assertRaisesRegex(FileError, "scan"):
            prepare(dict(item, pages="2"))
        scan = prepare(dict(item, pages="2", asImages=True))
        q = {"attachments":attachments([text, scan])}
        prompt, images = model_input(q)
        self.assertEqual(json.loads(prompt)["attachments"][1]["images"], [{"image":1,"page":2}])
        self.assertNotIn(images[0]["data"], prompt)
        with tempfile.TemporaryDirectory() as d:
            parts = codex_input(q, d)
            self.assertEqual(parts[1]["type"], "localImage")
            self.assertTrue(Path(parts[1]["path"]).read_bytes().startswith(b"\xff\xd8"))
            source = Path(d) / "test.pdf"
            source.write_bytes(raw)
            draft = extract(source, Path(d) / "work", "1-2", [(2,0,0,100,100)])
            self.assertTrue(draft["blocks"][-1]["needs_transcription"])
            self.assertTrue((Path(d) / "work" / draft["figures"][0]["image_path"]).is_file())
