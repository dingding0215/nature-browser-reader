"""Streaming model adapters. Credentials and service URLs stay on the local server."""
from dataclasses import dataclass
import json
import os
from queue import Queue, Empty
import shutil
import subprocess
import tempfile
from threading import Thread
from time import monotonic
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler, Request

from reader_files import model_input


class AgentError(Exception):
    """Public error code. Never forward provider errors or credentials to the page."""


@dataclass
class Model:
    label: str
    answer: object
    vision: bool = True


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def claude_parts(text, images):
    return [{"type": "text", "text": text}] + [
        {"type": "image", "source": {"type": "base64", "media_type": i["type"], "data": i["data"]}}
        for i in images
    ]


def api_request(kind, model, key, instructions, question):
    text, images = model_input(question)
    headers = {"Content-Type": "application/json", "Accept": "text/event-stream"}
    body = {"model": model, "stream": True}
    if kind == "claude":
        headers.update({"x-api-key": key, "anthropic-version": "2023-06-01"})
        body.update(system=instructions, max_tokens=4096,
                    messages=[{"role": "user", "content": claude_parts(text, images)}])
    else:
        if key:
            headers["Authorization"] = "Bearer " + key
        content = text
        if images:
            content = [{"type": "text", "text": text}] + [
                {"type": "image_url", "image_url": {"url": f"data:{i['type']};base64,{i['data']}"}}
                for i in images
            ]
        body["messages"] = [{"role": "system", "content": instructions}, {"role": "user", "content": content}]
    return headers, body


def sse_data(stream):
    lines = []
    for raw in stream:
        line = raw.decode("utf-8").rstrip("\r\n")
        if line.startswith("data:"):
            lines.append(line[5:].lstrip(" "))
        elif not line and lines:
            yield "\n".join(lines)
            lines = []
    if lines:
        yield "\n".join(lines)


def api_events(url, kind, model, key, instructions, question):
    headers, body = api_request(kind, model, key, instructions, question)
    request = Request(url, json.dumps(body, ensure_ascii=False).encode(), headers)
    handlers = [NoRedirect()]
    if kind == "local":
        handlers.append(ProxyHandler({}))
    ended = sent = False
    try:
        with build_opener(*handlers).open(request, timeout=120) as response:
            for data in sse_data(response):
                if data == "[DONE]":
                    ended = True
                    break
                event = json.loads(data)
                if event.get("error") or event.get("type") == "error":
                    raise AgentError("provider")
                text = ""
                if kind == "claude":
                    if event.get("type") == "message_stop":
                        ended = True
                        break
                    delta = event.get("delta", {})
                    if delta.get("stop_reason") == "max_tokens":
                        raise AgentError("incomplete")
                    if delta.get("type") == "text_delta":
                        text = delta.get("text")
                elif event.get("choices"):
                    choice = event["choices"][0]
                    if choice.get("finish_reason") in ("length", "content_filter"):
                        raise AgentError("incomplete")
                    ended |= choice.get("finish_reason") == "stop"
                    text = choice.get("delta", {}).get("content")
                if isinstance(text, str) and text:
                    sent = True
                    yield {"type": "delta", "text": text}
    except HTTPError as exc:
        exc.close()
        code = {401: "api_login", 403: "api_login", 429: "limit", 413: "image_size"}.get(exc.code, "provider")
        if exc.code in (400, 415, 422) and any(a["images"] for a in question.get("attachments", [])):
            code = "vision_request"
        raise AgentError(code) from exc
    except TimeoutError as exc:
        raise AgentError("timeout") from exc
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise AgentError("provider") from exc
    if not (sent and ended):
        raise AgentError("incomplete")


def claude_cli(executable, instructions, question, *, model=None, effort=None):
    """Use Claude Code's signed-in print mode with actions and custom integrations disabled."""
    msg = {"type": "user", "message": {"role": "user", "content": claude_parts(*model_input(question))}}
    cmd = [executable, "-p", "--safe-mode", "--tools", "", "--strict-mcp-config", "--mcp-config",
           '{"mcpServers":{}}', "--no-session-persistence", "--input-format", "stream-json",
           "--output-format", "stream-json", "--verbose", "--include-partial-messages",
           "--system-prompt", instructions]
    if model:
        cmd.extend(["--model", model])
    if effort:
        cmd.extend(["--effort", effort])
    try:
        with tempfile.TemporaryDirectory(prefix="reader-claude-") as folder, subprocess.Popen(
            cmd, cwd=folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ) as proc:
            queue = Queue()

            def pump():
                try:
                    proc.stdin.write(json.dumps(msg).encode() + b"\n")
                    proc.stdin.close()
                    for line in proc.stdout:
                        queue.put(line)
                except (ValueError, OSError):
                    pass
                finally:
                    queue.put(None)

            Thread(target=pump, daemon=True).start()
            sent = False
            deadline = monotonic() + 180
            try:
                while monotonic() < deadline:
                    try:
                        line = queue.get(timeout=2)
                    except Empty:
                        yield {"type": "ping"}
                        continue
                    if line is None:
                        raise AgentError("claude_cli")
                    item = json.loads(line)
                    if item.get("type") == "result":
                        if item.get("is_error") or not (sent or item.get("result")):
                            raise AgentError("claude_cli")
                        if not sent:
                            yield {"type": "delta", "text": item["result"]}
                        return
                    delta = item.get("event", {}).get("delta", {})
                    if delta.get("type") == "text_delta" and delta.get("text"):
                        sent = True
                        yield {"type": "delta", "text": delta["text"]}
                raise AgentError("timeout")
            finally:
                if proc.poll() is None:
                    proc.kill()
    except (OSError, ValueError, AttributeError) as exc:
        raise AgentError("claude_cli") from exc


def configured_models(instructions, codex=None, claude=None):
    from functools import partial
    models = {}
    if codex:
        models["codex"] = Model("Codex CLI", codex)
    executable = claude or shutil.which("claude")
    if executable:
        models["claude-code"] = Model("Claude Code", partial(claude_cli, executable, instructions))
    endpoints = [
        ("claude", "Claude", "ANTHROPIC", "https://api.anthropic.com/v1/messages"),
        ("gemini", "Gemini", "GEMINI", "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"),
        ("deepseek", "DeepSeek", "DEEPSEEK", "https://api.deepseek.com/chat/completions"),
        ("openai", "OpenAI", "OPENAI", "https://api.openai.com/v1/chat/completions"),
        ("local", "Local", "LOCAL", ""),
    ]
    for kind, label, prefix, url in endpoints:
        model = os.environ.get("READER_" + prefix + "_MODEL", "").strip()
        if not model:
            continue
        key = os.environ.get(prefix + "_API_KEY", "").strip()
        if kind == "local":
            base = os.environ.get("READER_LOCAL_BASE", "http://127.0.0.1:11434/v1").rstrip("/")
            parsed = urlsplit(base)
            if (parsed.hostname not in ("127.0.0.1", "localhost", "::1") or parsed.scheme not in ("http", "https")
                    or parsed.username is not None or parsed.query or parsed.fragment):
                raise ValueError("READER_LOCAL_BASE must be a loopback API base URL.")
            url = base + "/chat/completions"
            key = os.environ.get("READER_LOCAL_KEY", "")
        elif not key:
            raise ValueError(f"Set {prefix}_API_KEY or unset READER_{prefix}_MODEL.")
        vision = os.environ.get("READER_" + prefix + "_VISION", "0" if kind == "deepseek" else "1") == "1"
        models[kind] = Model(f"{label} · {model}", partial(api_events, url, kind, model, key, instructions), vision)
    return models
