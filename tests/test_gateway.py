"""AC6/AC7: a real LiteLLM gateway in front of stub upstreams. Slow: run with `pytest -m integration`."""
import json
import os
import socket
import urllib.error
import urllib.request

import pytest

from conftest import FakeUpstream
from eco_router.cli import main

pytestmark = pytest.mark.integration
KEY = {"x-litellm-api-key": "Bearer sk-eco-local"}


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def post(url, body, headers):
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


@pytest.fixture(scope="module")
def gw(tmp_path_factory):
    home = tmp_path_factory.mktemp("home")
    stubs = {"ergo": FakeUpstream("openai"), "deepseek": FakeUpstream("deepseek"), "haiku": FakeUpstream("anthropic")}
    cfg, port = home / "litellm.yaml", free_port()
    os.environ.update(ECO_ROUTER_HOME=str(home), AWS_BEARER_TOKEN_BEDROCK="x", DEEPSEEK_API_KEY="x",
                      ANTHROPIC_API_KEY="x")
    assert main(["config", "--out", str(cfg), "--upstream", f"ergo={stubs['ergo'].url}/v1",
                 "--upstream", f"deepseek={stubs['deepseek'].url}", "--upstream", f"haiku={stubs['haiku'].url}"]) == 0
    assert main(["gateway", "start", "--port", str(port), "--config", str(cfg)]) == 0, (home / "gateway.log").read_text()[-3000:]
    yield {"url": f"http://127.0.0.1:{port}", "port": port, "stubs": stubs, "home": home}
    main(["gateway", "stop", "--port", str(port)])
    for s in stubs.values():
        s.close()


def hits(gw):
    return {k: len(v.requests) for k, v in gw["stubs"].items()}


def ask(gw, model, tag=None):
    before = hits(gw)
    h = dict(KEY, **({"x-litellm-tags": tag} if tag else {}))
    post(gw["url"] + "/v1/messages", {"model": model, "max_tokens": 16,
                                      "messages": [{"role": "user", "content": "hi"}]}, h)
    after = hits(gw)
    return [k for k in after if after[k] != before[k]]


@pytest.mark.parametrize("backend", ["ergo", "deepseek", "haiku"])
def test_tier_alias_routes_by_tag(gw, backend):
    assert ask(gw, "eco-low", backend) == [backend]


def test_picker_model_ignores_coder_tag(gw):
    assert ask(gw, "claude-eco-deepseek-flash", "ergo") == ["deepseek"]


def test_picker_lists_eco_models(gw):
    req = urllib.request.Request(gw["url"] + "/v1/models", headers=KEY)
    ids = [m["id"] for m in json.load(urllib.request.urlopen(req))["data"]]
    assert {"claude-eco-haiku", "claude-eco-ergo", "claude-eco-deepseek-flash", "claude-eco-deepseek-pro"} <= set(ids)


def test_requests_without_gateway_key_are_rejected(gw):
    with pytest.raises(urllib.error.HTTPError) as e:
        post(gw["url"] + "/v1/messages", {"model": "eco-low", "max_tokens": 4,
                                          "messages": [{"role": "user", "content": "hi"}]}, {})
    assert e.value.code == 401


@pytest.mark.parametrize("pattern", ["fixed", "growing"])
@pytest.mark.parametrize("backend", ["ergo", "deepseek", "haiku"])
def test_cache_fields_survive_the_gateway(gw, backend, pattern, capsys):
    rc = main(["cache-test", "--base-url", gw["url"], "--model", "eco-medium", "--calls", "5", "--pattern", pattern,
               "--header", f"x-litellm-tags: {backend}", "--header", "x-litellm-api-key: Bearer sk-eco-local"])
    rep = json.loads(capsys.readouterr().out)
    assert rc == 0 and rep["hit_rate"] > 0.8, rep


def test_start_is_idempotent_and_status_reflects(gw, capsys):
    assert main(["gateway", "status", "--port", str(gw["port"])]) == 0
    assert main(["gateway", "start", "--port", str(gw["port"])]) == 0
    assert "already running" in capsys.readouterr().out


def test_stop_then_status_down_on_a_fresh_gateway(gw):
    other = free_port()
    assert main(["gateway", "status", "--port", str(other)]) == 1
    assert main(["gateway", "stop", "--port", str(other)]) == 0     # stopping nothing is fine


def test_cache_control_reaches_claude_upstream(gw):
    stub = gw["stubs"]["haiku"]
    n = len(stub.requests)
    post(gw["url"] + "/v1/messages",
         {"model": "eco-low", "max_tokens": 16,
          "system": [{"type": "text", "text": "stable prefix " * 50, "cache_control": {"type": "ephemeral"}}],
          "messages": [{"role": "user", "content": "hi"}]},
         dict(KEY, **{"x-litellm-tags": "haiku"}))
    body = stub.requests[n]["body"]
    assert json.dumps(body).count("cache_control") >= 1
