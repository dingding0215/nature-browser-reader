import http.client
import base64
import json
from pathlib import Path
import re
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/nature-browser-reader/scripts"))
from serve_reader import make_server
from reader_models import Model


class ReaderServerTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        reader = Path(scratch.name) / "reader.html"
        reader.write_text(
            '<meta name="reader-agent-session" content="">'
            '<script type="application/json" id="reader-data">{}</script>'
            '<script>document.title = "reader";</script>',
            encoding="utf-8",
        )
        self.questions = []
        self.server = make_server(reader, 0, self.answer)
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.port = self.server.server_port
        self.origin = f"http://127.0.0.1:{self.port}"
        status, headers, html = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("connect-src 'self'", headers["Content-Security-Policy"])
        self.assertIn("font-src data:;", headers["Content-Security-Policy"])
        self.assertIn("'sha256-", headers["Content-Security-Policy"])
        self.token = re.search(r'name="reader-agent-session" content="([A-Za-z0-9_-]+)"', html).group(1)

    def answer(self, question):
        self.questions.append(question)
        yield {"type": "delta", "text": "两项"}
        yield {"type": "delta", "text": "检查"}

    def request(self, method, path, data=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        try:
            conn.request(method, path, body=data, headers=headers or {})
            reply = conn.getresponse()
            return reply.status, dict(reply.getheaders()), reply.read().decode("utf-8")
        finally:
            conn.close()

    def post(self, question, origin=None, token=None, path="/api/ask"):
        return self.request("POST", path, json.dumps(question), {
            "Content-Type": "application/json",
            "Origin": self.origin if origin is None else origin,
            "X-Reader-Session": self.token if token is None else token,
        })

    def test_only_selected_html_is_served_on_loopback(self):
        self.assertEqual(self.request("GET", "/other.html")[0], 404)
        self.assertEqual(self.request("GET", "/", headers={"Host": "other.example"})[0], 403)
        self.assertEqual(self.server.server_address[0], "127.0.0.1")

    def test_untrusted_origin_and_missing_token_never_reach_agent(self):
        question = {"question": "为什么？", "language": "zh"}
        self.assertEqual(self.post(question, origin="https://elsewhere.example")[0], 403)
        self.assertEqual(self.post(question, token="")[0], 403)
        self.assertEqual(self.questions, [])

    def test_translation_and_archive_share_origin_and_session_protection(self):
        for path in ("/api/library", "/api/translate"):
            self.assertEqual(self.post({}, token="", path=path)[0], 403)
            self.assertEqual(self.post({}, origin="https://elsewhere.example", path=path)[0], 403)
        status, _, _ = self.post(dict(target="zh", text="Selected only", history=["private"],
                                      attachments=["private"]), path="/api/translate")
        self.assertEqual(status, 200)
        self.assertEqual(self.questions, [dict(target="zh", text="Selected only")])

    def test_selected_excerpt_and_history_stream_in_order(self):
        payload = {
            "question": "这一步是什么意思？", "language": "zh", "title": "Example",
            "excerpt": {"id": "S007", "text": "Pass both checks."},
            "history": [{"question": "前一段讲什么？", "answer": "关于测量。"}],
        }
        status, headers, body = self.post(payload)
        self.assertEqual(status, 200)
        self.assertIn("application/x-ndjson", headers["Content-Type"])
        chunks = [json.loads(line) for line in body.splitlines()]
        self.assertEqual(chunks, [
            {"type": "delta", "text": "两项"},
            {"type": "delta", "text": "检查"},
            {"type": "done"},
        ])
        self.assertEqual(self.questions, [payload])

    def test_invalid_context_is_rejected(self):
        payload = {"question": "read", "language": "en", "excerpt": {"id": "../notes", "text": "x"}}
        self.assertEqual(self.post(payload)[0], 400)
        payload["excerpt"] = {"id": "S001", "text": "x" * 5000}
        self.assertEqual(self.post(payload)[0], 400)
        self.assertEqual(self.questions, [])

    def test_preview_stays_local_and_requires_session(self):
        item = {"name":"notes.txt", "data":base64.b64encode(b"private text").decode()}
        self.assertEqual(self.post(item, token="", path="/api/prepare")[0], 403)
        status, _, body = self.post(item, path="/api/prepare")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["text"], "private text")
        self.assertEqual(self.questions, [])

    def test_no_provider_fallback_or_silent_image_drop(self):
        self.server.models["text"] = Model("Text", self.answer, False)
        payload = {"model":"unknown", "question":"why", "language":"en"}
        self.assertEqual(self.post(payload)[0], 400)
        payload.update(model="text", attachments=[{"name":"test.jpg", "images":[{"type":"image/jpeg","data":"/9j/"}]}])
        self.assertEqual(json.loads(self.post(payload)[2])["code"], "vision")
        self.assertEqual(self.questions, [])


if __name__ == "__main__":
    unittest.main()
