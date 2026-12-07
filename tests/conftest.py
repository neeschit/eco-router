import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from eco_router.cli import main

AGENT_TMPL = """---
name: {name}
description: {desc}
model: {model}
{effort}tools: Bash, Read, Edit, Write
---
You are {name}. Do the job from the brief.
"""

AGENTS = {
    "coder": ("Sonnet, low effort. Implementation.", "sonnet", "low"),
    "engine-coder": ("Sonnet, medium effort. Engine code.", "sonnet", "medium"),
    "plan-writer": ("Sonnet, xhigh effort. Plans.", "sonnet", "xhigh"),
    "test-coder": ("Sonnet, high effort. Writes tests.", "sonnet", "high"),
    "diff-reviewer": ("Sonnet. Small diff review.", "sonnet", None),
    "architect": ("Opus, xhigh effort. Design.", "opus", "xhigh"),
}


@pytest.fixture
def project(tmp_path):
    agents = tmp_path / ".claude" / "agents"
    agents.mkdir(parents=True)
    for name, (desc, model, effort) in AGENTS.items():
        (agents / f"{name}.md").write_text(AGENT_TMPL.format(
            name=name, desc=desc, model=model,
            effort=f"effort: {effort}\n" if effort else ""))
    return tmp_path


@pytest.fixture
def eco(capsys):
    def run(*argv):
        rc = main([str(a) for a in argv])
        out = capsys.readouterr()
        return rc, out.out, out.err
    return run


def settings(project):
    p = project / ".claude" / "settings.local.json"
    return json.loads(p.read_text()) if p.exists() else {}


class FakeUpstream:
    """Fake LLM API with simulated prefix caching. mode: anthropic|openai|deepseek|nocache."""

    def __init__(self, mode):
        self.mode, self.seen, self.requests = mode, [], []
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.requests.append({"path": self.path, "headers": dict(self.headers), "body": body})
                self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers()
                self.wfile.write(json.dumps(outer.respond(self.path, body)).encode())

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def respond(self, path, body):
        text = (json.dumps(body.get("system", "")) + json.dumps(body.get("instructions", ""))
                + json.dumps(body.get("messages", body.get("input", []))))
        tokens = len(text) // 4
        common = 0 if self.mode == "nocache" else max((os.path.commonprefix([text, t]).__len__() for t in self.seen), default=0)
        self.seen.append(text)
        cached = common // 4
        hit = cached > 0
        if path.endswith("/messages"):
            nocache = self.mode == "nocache"
            usage = {"input_tokens": tokens if nocache else 10,
                     "cache_read_input_tokens": cached,
                     "cache_creation_input_tokens": 0 if nocache else tokens - cached,
                     "output_tokens": 5}
            return {"id": "m", "type": "message", "role": "assistant", "model": "stub",
                    "content": [{"type": "text", "text": "ok"}], "usage": usage}
        if path.endswith("/responses"):          # OpenAI Responses API (how LiteLLM reaches Ergo)
            return {"id": "r", "object": "response", "created_at": 1700000000, "status": "completed", "model": "stub",
                    "output": [{"type": "message", "id": "msg_1", "status": "completed", "role": "assistant",
                                "content": [{"type": "output_text", "text": "ok", "annotations": []}]}],
                    "parallel_tool_calls": True, "tool_choice": "auto", "tools": [],
                    "usage": {"input_tokens": tokens, "output_tokens": 5, "total_tokens": tokens + 5,
                              "input_tokens_details": {"cached_tokens": cached},
                              "output_tokens_details": {"reasoning_tokens": 0}}}
        usage = {"prompt_tokens": tokens, "completion_tokens": 5, "total_tokens": tokens + 5}
        if self.mode == "deepseek":
            usage.update(prompt_cache_hit_tokens=cached, prompt_cache_miss_tokens=tokens - cached)
        else:
            usage["prompt_tokens_details"] = {"cached_tokens": cached}
        return {"id": "c", "object": "chat.completion", "model": "stub",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": "ok"}, "finish_reason": "stop"}],
                "usage": usage}

    def close(self):
        self.server.shutdown()


@pytest.fixture
def upstream():
    made = []
    def make(mode):
        u = FakeUpstream(mode); made.append(u); return u
    yield make
    for u in made: u.close()


@pytest.fixture(autouse=True)
def eco_home(tmp_path_factory, monkeypatch):
    """Isolated state dir; ergo and deepseek start out cache-verified (tests that care remove it)."""
    home = tmp_path_factory.mktemp("ecohome")
    monkeypatch.setenv("ECO_ROUTER_HOME", str(home))
    (home / "verified.json").write_text(json.dumps(
        {b: {"hit_rate": 0.95, "at": time.time()} for b in ("ergo", "deepseek")}))
    return home
