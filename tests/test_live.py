"""AC8: real providers through the gateway. Skipped unless keys are in the environment
(AWS_BEARER_TOKEN_BEDROCK, DEEPSEEK_API_KEY, ANTHROPIC_API_KEY). Run: pytest -m live -s"""
import json
import os
import socket

import pytest

from eco_router.cli import main

pytestmark = pytest.mark.live
NEEDS = {"ergo": "AWS_BEARER_TOKEN_BEDROCK", "deepseek": "DEEPSEEK_API_KEY", "haiku": "ANTHROPIC_API_KEY"}


@pytest.fixture(scope="module")
def live_gw(tmp_path_factory):
    home = tmp_path_factory.mktemp("home")
    os.environ["ECO_ROUTER_HOME"] = str(home)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
    assert main(["config", "--out", str(home / "l.yaml")]) == 0
    assert main(["gateway", "start", "--port", str(port), "--config", str(home / "l.yaml")]) == 0
    yield f"http://127.0.0.1:{port}"
    main(["gateway", "stop", "--port", str(port)])


@pytest.mark.parametrize("backend", NEEDS)
def test_backend_caches_through_gateway(request, backend, capsys):
    if not os.environ.get(NEEDS[backend]):
        pytest.skip(f"{NEEDS[backend]} not set")
    live_gw = request.getfixturevalue("live_gw")      # start the gateway only when a key exists
    rc = main(["cache-test", "--base-url", live_gw, "--model", "eco-medium", "--calls", "5", "--prefix-tokens", "4000",
               "--header", f"x-litellm-tags: {backend}", "--header", "x-litellm-api-key: Bearer sk-eco-local",
               "--min-hit-rate", "0.8"])
    rep = json.loads(capsys.readouterr().out)
    assert rc == 0, rep
