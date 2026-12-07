import json

import pytest


def run(eco, up, api="anthropic", *extra, calls=4):
    return eco("cache-test", "--base-url", up.url, "--model", "m", "--api", api, "--calls", calls,
               "--prefix-tokens", 2000, "--min-hit-rate", 0.8, *extra)


@pytest.mark.parametrize("api,mode", [("anthropic", "anthropic"), ("openai", "openai"), ("openai", "deepseek")])
def test_passes_when_prefix_is_cached(eco, upstream, api, mode):
    rc, out, _ = run(eco, upstream(mode), api)
    rep = json.loads(out)
    assert rc == 0 and rep["passed"] is True and rep["hit_rate"] > 0.9
    assert len(rep["calls"]) == 4 and rep["calls"][0]["cache_read"] == 0 and rep["calls"][1]["cache_read"] > 1000


@pytest.mark.parametrize("api", ["anthropic", "openai"])
def test_fails_when_nothing_is_cached(eco, upstream, api):
    rc, out, _ = run(eco, upstream("nocache"), api)
    rep = json.loads(out)
    assert rc == 1 and rep["passed"] is False and rep["hit_rate"] == 0


def test_cost_from_price_table(eco, upstream):
    rc, out, _ = run(eco, upstream("anthropic"), "anthropic", "--price", "1,3,0.03,1.25")
    rep = json.loads(out)
    c = rep["calls"]
    want = sum(x["input_tokens"] * 1 + x["output_tokens"] * 3 + x["cache_read"] * 0.03 + x["cache_write"] * 1.25
               for x in c) / 1e6
    assert rep["cost_usd"] == pytest.approx(want)


def test_custom_headers_are_sent(eco, upstream):
    up = upstream("anthropic")
    run(eco, up, "anthropic", "--header", "x-litellm-tags: ergo", calls=2)
    assert len(up.requests) == 2
    assert all({k.lower(): v for k, v in r["headers"].items()}.get("x-litellm-tags") == "ergo" for r in up.requests)


def test_prefix_is_identical_across_calls(eco, upstream):
    up = upstream("openai")
    run(eco, up, "openai", calls=3)
    sys = [json.dumps(r["body"]["messages"][0]) for r in up.requests]
    assert len(set(sys)) == 1


def test_unreachable_upstream_is_a_clear_error(eco):
    rc, _, err = eco("cache-test", "--base-url", "http://127.0.0.1:1", "--model", "m", "--calls", 2)
    assert rc == 2 and "127.0.0.1:1" in err


@pytest.mark.parametrize("api,mode", [("anthropic", "anthropic"), ("openai", "openai"), ("openai", "deepseek")])
def test_growing_conversation_keeps_hitting(eco, upstream, api, mode):
    rc, out, _ = run(eco, upstream(mode), api, "--pattern", "growing", calls=6)
    rep = json.loads(out)
    assert rc == 0 and rep["pattern"] == "growing" and rep["hit_rate"] > 0.8
    assert all(c["cache_read"] > 1000 for c in rep["calls"][1:])


@pytest.mark.parametrize("api", ["anthropic", "openai"])
def test_growing_conversation_fails_without_cache(eco, upstream, api):
    rc, out, _ = run(eco, upstream("nocache"), api, "--pattern", "growing", calls=4)
    assert rc == 1 and json.loads(out)["hit_rate"] == 0


def test_growing_requests_extend_the_previous_one(eco, upstream):
    up = upstream("openai")
    run(eco, up, "openai", "--pattern", "growing", calls=4)
    msgs = [r["body"]["messages"] for r in up.requests]
    assert [len(m) for m in msgs] == [2, 4, 6, 8]
    for a, b in zip(msgs, msgs[1:]):
        assert b[: len(a)] == a                      # byte-identical prefix: what makes caching possible


def test_anthropic_requests_mark_the_prefix_cacheable(eco, upstream):
    up = upstream("anthropic")
    run(eco, up, "anthropic", calls=2)
    assert up.requests[0]["body"]["system"][0]["cache_control"] == {"type": "ephemeral"}
