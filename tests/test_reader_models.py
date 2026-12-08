from http.server import BaseHTTPRequestHandler, HTTPServer
import io
import json
import os
from pathlib import Path
import sys
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/nature-browser-reader/scripts"))
from reader_models import AgentError, api_events, configured_models, claude_cli

QUESTION = {"question":"Explain", "language":"en", "attachments":[
    {"name":"note.md","text":"Second row","images":[]},
    {"name":"plot.jpg","text":"","images":[{"type":"image/jpeg","data":"abc"}]}]}


class Endpoint(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        self.server.received = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.auth = self.headers.get("Authorization") or self.headers.get("x-api-key")
        if self.path == "/redirect":
            self.send_response(307)
            self.send_header("Location", "/unexpected")
            self.end_headers()
            return
        if self.path == "/denied":
            self.send_error(401)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        if self.path == "/claude":
            data = [{"type":"content_block_delta","delta":{"type":"text_delta","text":"看图"}},
                    {"type":"message_stop"}]
        else:
            data = [{"choices":[{"delta":{"reasoning_content":"private"}}]},
                    {"choices":[{"delta":{"content":"看图"}}]}]
            if self.path != "/broken":
                data.append("[DONE]")
        for item in data:
            s = item if isinstance(item, str) else json.dumps(item, ensure_ascii=False)
            self.wfile.write(("data: " + s + "\n\n").encode())


class Models(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), Endpoint)
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_stream_and_image_formats(self):
        for kind in ("local", "gemini", "deepseek", "openai", "claude"):
            with self.subTest(kind=kind):
                events = list(api_events(self.base+"/"+kind, kind, "sample", "dummy", "system", QUESTION))
                self.assertEqual(events, [{"type":"delta","text":"看图"}])
                body = self.server.received
                text, image = body["messages"][-1]["content"]
                self.assertIn("Second row", text["text"])
                self.assertTrue(body["stream"])
                if kind == "claude":
                    self.assertEqual(image["source"]["media_type"], "image/jpeg")
                    self.assertEqual(self.server.auth, "dummy")
                else:
                    self.assertEqual(image["image_url"]["url"], "data:image/jpeg;base64,abc")
                    self.assertEqual(self.server.auth, "Bearer dummy")

    def test_errors_and_redirect(self):
        for path, code in [("denied","api_login"), ("broken","incomplete"), ("redirect","provider")]:
            with self.assertRaisesRegex(AgentError, code):
                list(api_events(self.base+"/"+path, "local", "sample", "", "system", QUESTION))

    @patch("reader_models.shutil.which", return_value=None)
    def test_configuration_without_codex(self, _):
        with patch.dict(os.environ, {"READER_LOCAL_MODEL":"vision", "READER_LOCAL_BASE":self.base,
                                     "READER_DEEPSEEK_MODEL":"text", "DEEPSEEK_API_KEY":"dummy"}, clear=True):
            models = configured_models("system")
            self.assertFalse(models["deepseek"].vision)
            self.assertTrue(models["local"].vision)
            self.assertEqual(list(models["local"].answer(QUESTION))[0]["text"], "看图")
            os.environ["READER_LOCAL_BASE"] = "http://outside.example"
            with self.assertRaises(ValueError):
                configured_models("system")

    @patch("reader_models.subprocess.Popen")
    def test_claude_code_stream_contract(self, popen):
        proc = popen.return_value.__enter__.return_value
        proc.stdin = io.BytesIO()
        proc.stdin.close = lambda: None
        proc.stdout = io.BytesIO(b'{"type":"stream_event","event":{"delta":{"type":"text_delta","text":"answer"}}}\n'
                                 b'{"type":"result","result":"answer","is_error":false}\n')
        events = list(claude_cli("claude", "system", QUESTION))
        self.assertEqual([e["text"] for e in events if e["type"] == "delta"], ["answer"])
        self.assertEqual(json.loads(proc.stdin.getvalue())["message"]["content"][1]["type"], "image")
        self.assertIn("--strict-mcp-config", popen.call_args.args[0])
