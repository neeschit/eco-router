"""Caching gate: ergo/deepseek can only be enabled after `eco cache-test --record` passed recently."""
import json
import time

import pytest

from conftest import settings


def unverify(home):
    (home / "verified.json").unlink()


def record(eco, up, backend, **kw):
    return eco("cache-test", "--base-url", up.url, "--model", "m", "--calls", 3, "--prefix-tokens", 2000,
               "--record", backend)


def test_unverified_backend_is_refused(project, eco, eco_home):
    unverify(eco_home)
    rc, _, err = eco("coder", "ergo", "-p", project)
    assert rc == 2 and "eco verify ergo" in err and "..." not in err
    assert settings(project) == {}


def unverify_backend(home, backend):
    p = home / "verified.json"
    data = json.loads(p.read_text())
    data.pop(backend, None)
    p.write_text(json.dumps(data))


def test_default_coder_falls_back_to_haiku_until_deepseek_is_verified(project, eco, eco_home):
    unverify_backend(eco_home, "deepseek")
    rc, _, err = eco("coder", "-p", project)
    assert rc == 0
    assert "deepseek not usable" in err and "using haiku" in err and "eco verify deepseek" in err
    assert json.loads((project / ".claude" / "eco.json").read_text())["coder"] == "haiku"
    assert settings(project)["env"]["ANTHROPIC_CUSTOM_HEADERS"].endswith("x-litellm-tags: haiku")


def test_default_coder_falls_back_when_verification_has_expired(project, eco, eco_home):
    (eco_home / "verified.json").write_text(json.dumps(
        {"deepseek": {"hit_rate": 0.95, "at": time.time() - 15 * 86400}}))
    rc, _, err = eco("coder", "-p", project)
    assert rc == 0 and "expired" in err and "using haiku" in err
    assert json.loads((project / ".claude" / "eco.json").read_text())["coder"] == "haiku"


def test_explicit_unverified_deepseek_is_still_refused(project, eco, eco_home):
    unverify_backend(eco_home, "deepseek")
    rc, _, err = eco("coder", "deepseek", "-p", project)
    assert rc == 2 and "eco verify deepseek" in err
    assert settings(project) == {} and not (project / ".claude" / "eco.json").exists()


def test_force_skips_the_gate_for_the_default_coder(project, eco, eco_home):
    unverify_backend(eco_home, "deepseek")
    assert eco("coder", "--force", "-p", project)[0] == 0
    assert json.loads((project / ".claude" / "eco.json").read_text())["coder"] == "deepseek"


def test_force_sets_an_explicit_unverified_deepseek(project, eco, eco_home):
    unverify_backend(eco_home, "deepseek")
    assert eco("coder", "deepseek", "--force", "-p", project)[0] == 0
    assert json.loads((project / ".claude" / "eco.json").read_text())["coder"] == "deepseek"
    assert settings(project)["env"]["ANTHROPIC_CUSTOM_HEADERS"].endswith("x-litellm-tags: deepseek")


def test_force_overrides_the_gate(project, eco, eco_home):
    unverify(eco_home)
    assert eco("coder", "ergo", "--force", "-p", project)[0] == 0
    assert settings(project)["env"]["ANTHROPIC_CUSTOM_HEADERS"].endswith("x-litellm-tags: ergo")


def test_passing_cache_test_with_record_unlocks(project, eco, eco_home, upstream):
    unverify(eco_home)
    assert record(eco, upstream("anthropic"), "ergo")[0] == 0
    assert eco("coder", "ergo", "-p", project)[0] == 0
    assert json.loads((eco_home / "verified.json").read_text())["ergo"]["hit_rate"] > 0.8


def test_failing_cache_test_revokes(project, eco, eco_home, upstream):
    assert record(eco, upstream("nocache"), "ergo")[0] == 1
    assert eco("coder", "ergo", "-p", project)[0] == 2
    assert eco("coder", "deepseek", "-p", project)[0] == 0          # other backends unaffected


def test_orchestrator_models_follow_their_backend(project, eco, eco_home):
    (eco_home / "verified.json").write_text(json.dumps({"ergo": {"hit_rate": 1, "at": time.time()}}))
    assert eco("orch", "ergo", "-p", project)[0] == 0
    assert eco("orch", "deepseek-flash", "-p", project)[0] == 2
    assert eco("orch", "deepseek-pro", "-p", project)[0] == 2


def test_claude_haiku_needs_no_verification(project, eco, eco_home):
    unverify(eco_home)
    assert eco("coder", "haiku", "-p", project)[0] == 0
    assert eco("orch", "haiku", "-p", project)[0] == 0


def test_turning_things_off_is_never_gated(project, eco, eco_home):
    eco("coder", "ergo", "-p", project)
    unverify(eco_home)
    assert eco("coder", "off", "-p", project)[0] == 0 and eco("off", "-p", project)[0] == 0


def test_verification_expires_after_14_days(project, eco, eco_home):
    (eco_home / "verified.json").write_text(json.dumps({"ergo": {"hit_rate": 1, "at": time.time() - 15 * 86400}}))
    rc, _, err = eco("coder", "ergo", "-p", project)
    assert rc == 2 and "expired" in err


def test_status_shows_the_effective_coder_and_fallback(project, eco, eco_home):
    eco("coder", "deepseek", "-p", project)
    st = json.loads(eco("status", "-p", project)[1])
    assert (st["effective"], st["fallback"]) == ("deepseek", None)
    unverify_backend(eco_home, "deepseek")
    st = json.loads(eco("status", "-p", project)[1])
    assert st["effective"] == "haiku" and "eco verify deepseek" in st["fallback"]
    eco("off", "-p", project)
    st = json.loads(eco("status", "-p", project)[1])
    assert (st["effective"], st["fallback"]) == (None, None)


def test_status_shows_verification(project, eco, eco_home):
    rc, out, _ = eco("status", "-p", project)
    v = json.loads(out)["verified"]
    assert v["ergo"] is True and v["deepseek"] is True and v["haiku"] is True
    unverify(eco_home)
    assert json.loads(eco("status", "-p", project)[1])["verified"]["ergo"] is False


def verify(eco, up, backend="ergo", *extra):
    return eco("verify", backend, "--base-url", up.url, "--no-start", *extra)


def test_verify_runs_the_cache_test_through_the_gateway_with_the_right_headers(eco, eco_home, upstream):
    unverify(eco_home)
    up = upstream("anthropic")
    rc, out, err = verify(eco, up, "deepseek")
    assert rc == 0, err
    h = {k.lower(): v for k, v in up.requests[0]["headers"].items()}
    assert h["x-litellm-tags"] == "deepseek" and h["x-litellm-api-key"] == "Bearer sk-eco-local"
    assert up.requests[0]["body"]["model"] == "eco-medium" and len(up.requests) == 5


def test_verify_prints_a_readable_summary_with_cost(eco, eco_home, upstream):
    rc, out, _ = verify(eco, upstream("anthropic"))
    assert rc == 0 and "PASS" in out and "hit rate" in out and "$" in out


def test_verify_unlocks_the_gate_and_a_failure_revokes_it(project, eco, eco_home, upstream):
    unverify(eco_home)
    assert eco("coder", "ergo", "-p", project)[0] == 2
    assert verify(eco, upstream("anthropic"))[0] == 0
    assert eco("coder", "ergo", "-p", project)[0] == 0
    rc, out, _ = verify(eco, upstream("nocache"))
    assert rc == 1 and "FAIL" in out
    assert eco("coder", "ergo", "-p", project)[0] == 2


def test_verify_unreachable_gateway_says_how_to_start_it(eco, eco_home):
    rc, _, err = eco("verify", "ergo", "--base-url", "http://127.0.0.1:1", "--no-start")
    assert rc == 2 and "eco up" in err


def test_verify_only_offers_the_non_claude_backends(eco, eco_home):
    rc, _, err = eco("verify", "haiku", "--no-start")
    assert rc == 2 and "haiku" in err and "invalid choice" in err
