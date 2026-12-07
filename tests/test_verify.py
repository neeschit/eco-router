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
    assert rc == 2 and "cache-test" in err and "ergo" in err
    assert settings(project) == {}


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


def test_status_shows_verification(project, eco, eco_home):
    rc, out, _ = eco("status", "-p", project)
    v = json.loads(out)["verified"]
    assert v["ergo"] is True and v["deepseek"] is True and v["haiku"] is True
    unverify(eco_home)
    assert json.loads(eco("status", "-p", project)[1])["verified"]["ergo"] is False
