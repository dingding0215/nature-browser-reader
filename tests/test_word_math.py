from pathlib import Path
import re
import sys
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/nature-browser-reader/scripts"))
import word_math  # noqa: E402

def sample_docx():
    """Build a Word XML and WMF test case entirely from synthetic records."""
    import io
    import struct
    import zipfile

    def record(code, data):
        return struct.pack("<IH", 3 + len(data) // 2, code) + data

    def font(name, size, italic=0):
        data = struct.pack("<5h8B32s", -size, 0, 0, 0, 400, italic, 0, 0, 0, 0, 0, 0, 0, name)
        return record(0x02FB, data)

    def text(index, x, y, value, steps):
        data = struct.pack("<4h", y, x, len(value), 0) + value
        data += bytes(len(value) % 2) + struct.pack("<%dh" % len(steps), *steps)
        return record(0x012D, struct.pack("<H", index)) + record(0x0A32, data)

    records = [
        record(0x020C, struct.pack("<hh", 600, 2304)),
        record(0x012E, struct.pack("<H", 24)),
        font(b"Times New Roman", 384, 1), font(b"Symbol", 220),
        text(0, 60, 400, b"xy", [900, 200]),
        text(1, 260, 520, bytes([165]), [160]),
        text(1, 1180, 180, b"s", [160]),
        record(0x0214, struct.pack("<hh", 85, 45)),
        record(0x0213, struct.pack("<hh", 85, 230)),
        record(0, b""),
    ]
    sizes = [len(r) // 2 for r in records]
    header = struct.pack("<HHHIHIH", 1, 9, 768, 9 + sum(sizes), 2, max(sizes), 0)
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as z:
        z.writestr("word/media/test.wmf", header + b"".join(records))
        z.writestr("word/_rels/document.xml.rels", '<Relationships><Relationship Id="img" Target="media/test.wmf"/></Relationships>')
        z.writestr("word/document.xml", (
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
            'xmlns:v="urn:schemas-microsoft-com:vml"><w:body><w:p><w:r><w:t>例</w:t>'
            '<w:object><v:shape style="width:72pt;height:19pt"><v:imagedata r:id="img"/>'
            '</v:shape></w:object><w:t>。</w:t></w:r></w:p></w:body></w:document>'
        ))
    return stream.getvalue()


M = "http://schemas.openxmlformats.org/officeDocument/2006/math"


def omml(xml):
    return ET.fromstring(f'<m:oMath xmlns:m="{M}">{xml}</m:oMath>')


class MathTypeTests(unittest.TestCase):
    def setUp(self):
        self.doc = word_math.read_docx(sample_docx())
        self.entry = self.doc["math"]["M0001"]

    def test_object_becomes_inline_token(self):
        self.assertEqual(self.doc["blocks"][0]["text"], "例⟦M0001⟧。")

    def test_glyphs_keep_their_metafile_positions(self):
        svg = self.entry["svg"]
        self.assertIn('viewBox="0 0 2304 600"', svg)
        self.assertRegex(svg, r'<text x="60 960" y="400" font-size="384"[^>]*font-style="italic"[^>]*>xy</text>')
        self.assertIn(">σ<", svg)
        self.assertIn(">∞<", svg)
        self.assertEqual(svg.count("<line "), 1)

    def test_size_matches_word_layout(self):
        self.assertAlmostEqual(self.entry["width_em"], 6.0, places=2)
        self.assertAlmostEqual(self.entry["width_pt"] / self.entry["width_em"], 12.0, places=1)
        self.assertNotIn("scale", self.entry)

    def test_sanitiser_rejects_scripts(self):
        self.assertTrue(word_math.clean_svg(self.entry["svg"]))
        self.assertEqual(word_math.clean_svg('<svg xmlns="http://www.w3.org/2000/svg"><script>x</script></svg>'), "")
        self.assertEqual(word_math.clean_svg('<svg xmlns="http://www.w3.org/2000/svg" onload="x"></svg>'), "")


class OmmlTests(unittest.TestCase):
    def test_scripts_accents_and_fences(self):
        sample = omml(
            '<m:sSubSup><m:e><m:r><m:t>σ</m:t></m:r></m:e><m:sub><m:r><m:t>u</m:t></m:r></m:sub>'
            '<m:sup><m:r><m:t>2</m:t></m:r></m:sup></m:sSubSup>'
            '<m:acc><m:accPr><m:chr m:val="̂"/></m:accPr><m:e><m:r><m:t>R</m:t></m:r></m:e></m:acc>'
            '<m:d><m:e><m:f><m:num><m:r><m:t>a</m:t></m:r></m:num><m:den><m:r><m:t>b</m:t></m:r></m:den></m:f></m:e></m:d>')
        self.assertEqual(re.sub(r"\s+", " ", word_math.omml_to_latex(sample)),
                         r"{\sigma}_{u}^{2}\hat{R}\left( \frac{a}{b} \right)")

    def test_nary_and_radical(self):
        sample = omml('<m:nary><m:naryPr><m:chr m:val="∑"/></m:naryPr><m:sub><m:r><m:t>i</m:t></m:r></m:sub>'
                      '<m:sup><m:r><m:t>n</m:t></m:r></m:sup><m:e><m:r><m:t>x</m:t></m:r></m:e></m:nary>'
                      '<m:rad><m:radPr><m:degHide m:val="1"/></m:radPr><m:deg/><m:e><m:r><m:t>y</m:t></m:r></m:e></m:rad>')
        self.assertEqual(word_math.omml_to_latex(sample), r"\sum_{i}^{n} x\sqrt{y}")


class AttachTests(unittest.TestCase):
    def test_existing_ids_and_translations_stay(self):
        source = {"blocks": [{"id": "S0002", "order": 1, "type": "paragraph", "original_text": "例。", "translation": "rate,"}]}
        result, _images, report = word_math.attach(source, sample_docx())
        block = result["blocks"][0]
        self.assertEqual(block["id"], "S0002")
        self.assertEqual(block["original_text"], "例⟦M0001⟧。")
        self.assertEqual(report["stale_translations"], ["S0002"])
        self.assertEqual(block["translation"], "rate,")
        self.assertIn("M0001", result["math"])


class RenderTests(unittest.TestCase):
    def test_reader_draws_the_svg_and_copies_a_readable_formula(self):
        import render_reader
        source = {"paper": {"title": "t"}, "math": word_math.read_docx(sample_docx())["math"],
                  "blocks": [{"id": "S0001", "type": "paragraph", "original_text": "例⟦M0001⟧。", "translation": ""}]}
        guide = {"cards": [{"title": "x", "body": "x", "sources": ["S0001"]}]}
        html = render_reader.render_reader(source, guide)
        self.assertIn('<span class="word-math"', html)
        self.assertIn('<span class="math-source" hidden>[公式 x_{∞}y^{σ}]</span>', html)
        self.assertNotIn("公式未能转换", html)


if __name__ == "__main__":
    unittest.main()
