import json

import pytest

from conftest import settings

KEY_HDR = "x-litellm-api-key: Bearer sk-eco-local"


def eco_state(project):
    p = project / ".claude" / "eco.json"
    return json.loads(p.read_text()) if p.exists() else None


def test_coder_without_a_value_sets_deepseek(project, eco):
    rc, _, err = eco("coder", "-p", project)
    assert rc == 0, err
    assert eco_state(project)["coder"] == "deepseek"
    assert settings(project)["env"]["ANTHROPIC_CUSTOM_HEADERS"].endswith("x-litellm-tags: deepseek")


def test_coder_without_a_value_ends_where_explicit_deepseek_does(project, eco):
    assert eco("coder", "-p", project)[0] == 0
    default_env, default_state = settings(project)["env"], eco_state(project)
    assert eco("coder", "deepseek", "-p", project)[0] == 0
    assert (settings(project)["env"], eco_state(project)) == (default_env, default_state)


@pytest.mark.parametrize("value", ["haiku", "ergo"])
def test_explicit_coder_backends_still_switch(project, eco, value):
    assert eco("coder", value, "-p", project)[0] == 0
    assert eco_state(project)["coder"] == value
    assert settings(project)["env"]["ANTHROPIC_CUSTOM_HEADERS"].endswith(f"x-litellm-tags: {value}")


def test_explicit_off_still_removes_the_coder(project, eco):
    eco("coder", "haiku", "-p", project)
    assert eco("coder", "off", "-p", project)[0] == 0
    assert (eco_state(project) or {}).get("coder") is None
    assert "ANTHROPIC_CUSTOM_HEADERS" not in settings(project).get("env", {})


def test_orch_without_a_value_is_still_a_usage_error(project, eco):
    rc, _, err = eco("orch", "-p", project)
    assert rc == 2 and "value" in err
    assert settings(project) == {} and eco_state(project) is None


def test_coder_sets_gateway_env_with_tag(project, eco):
    assert eco("coder", "ergo", "-p", project)[0] == 0
    env = settings(project)["env"]
    assert env["ANTHROPIC_BASE_URL"] == "http://127.0.0.1:4000"
    assert env["ANTHROPIC_CUSTOM_HEADERS"] == KEY_HDR + "\nx-litellm-tags: ergo"
    assert env["CLAUDE_CODE_ENABLE_GATEWAY_MODEL_DISCOVERY"] == "1"
    assert "ANTHROPIC_MODEL" not in env


def test_orch_alone_has_no_tag_header(project, eco):
    assert eco("orch", "deepseek-flash", "-p", project)[0] == 0
    env = settings(project)["env"]
    assert env["ANTHROPIC_MODEL"] == "claude-eco-deepseek-flash"
    assert env["ANTHROPIC_CUSTOM_HEADERS"] == KEY_HDR


def test_other_settings_are_preserved(project, eco):
    p = project / ".claude" / "settings.local.json"
    p.write_text(json.dumps({"permissions": {"allow": ["Bash(ls)"]}, "env": {"FOO": "1"}}))
    eco("coder", "haiku", "-p", project)
    s = settings(project)
    assert s["permissions"] == {"allow": ["Bash(ls)"]} and s["env"]["FOO"] == "1"
    assert s["env"]["ANTHROPIC_BASE_URL"]


def test_idempotent(project, eco):
    eco("coder", "ergo", "-p", project); first = settings(project)
    assert first["env"]["ANTHROPIC_BASE_URL"]
    eco("coder", "ergo", "-p", project)
    assert settings(project) == first


def test_switching_backend_changes_only_the_tag(project, eco):
    eco("coder", "ergo", "-p", project); eco("coder", "deepseek", "-p", project)
    assert settings(project)["env"]["ANTHROPIC_CUSTOM_HEADERS"].endswith("x-litellm-tags: deepseek")


def test_coder_off_keeps_orch(project, eco):
    eco("orch", "ergo", "-p", project); eco("coder", "haiku", "-p", project)
    eco("coder", "off", "-p", project)
    env = settings(project)["env"]
    assert env["ANTHROPIC_MODEL"] == "claude-eco-ergo"
    assert env["ANTHROPIC_CUSTOM_HEADERS"] == KEY_HDR


def test_off_removes_only_eco_keys(project, eco):
    p = project / ".claude" / "settings.local.json"
    p.write_text(json.dumps({"permissions": {"allow": ["x"]}, "env": {"FOO": "1"}}))
    eco("coder", "ergo", "-p", project); eco("orch", "haiku", "-p", project)
    assert eco("off", "-p", project)[0] == 0
    assert settings(project) == {"permissions": {"allow": ["x"]}, "env": {"FOO": "1"}}
    assert not (project / ".claude" / "eco.json").exists()


def test_off_on_clean_project_is_a_noop(project, eco):
    assert eco("off", "-p", project)[0] == 0
    assert settings(project) == {}


@pytest.mark.parametrize("key,val", [("ANTHROPIC_BASE_URL", "https://proxy.example"),
                                     ("ANTHROPIC_CUSTOM_HEADERS", "x-corp: 1")])
def test_refuses_to_clobber_foreign_env(project, eco, key, val):
    p = project / ".claude" / "settings.local.json"
    p.write_text(json.dumps({"env": {key: val}}))
    rc, _, err = eco("coder", "ergo", "-p", project)
    assert rc == 2 and key in err
    assert settings(project) == {"env": {key: val}}


def test_unknown_backend_is_rejected(project, eco):
    rc, _, err = eco("coder", "gpt", "-p", project)
    assert rc == 2 and "gpt" in err
    assert eco("orch", "ergo-mini", "-p", project)[0] == 2
    assert settings(project) == {}


def test_status_reports_modes(project, eco):
    eco("coder", "deepseek", "-p", project); eco("orch", "ergo", "-p", project)
    rc, out, _ = eco("status", "-p", project)
    assert rc == 0 and {k: json.loads(out)[k] for k in ("coder", "orch")} == {"coder": "deepseek", "orch": "ergo"}
    eco("off", "-p", project)
    st = json.loads(eco("status", "-p", project)[1])
    assert (st["coder"], st["orch"]) == (None, None)


def test_writes_nothing_outside_dot_claude(project, eco):
    before = {p for p in project.rglob("*") if ".claude" not in p.parts}
    eco("coder", "ergo", "-p", project); eco("agents", "sync", "-p", project)
    assert settings(project)["env"]
    assert {p for p in project.rglob("*") if ".claude" not in p.parts} == before


def test_status_warns_when_session_predates_the_switch(project, eco, monkeypatch):
    from eco_router.config import GATEWAY_URL
    eco("coder", "deepseek", "-p", project)
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.delenv("ANTHROPIC_BASE_URL", raising=False)
    st = json.loads(eco("status", "-p", project)[1])
    assert "new session" in st["warning"]
    monkeypatch.setenv("ANTHROPIC_BASE_URL", GATEWAY_URL)
    assert "warning" not in json.loads(eco("status", "-p", project)[1])


def test_status_no_warning_when_off(project, eco, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_BASE_URL", raising=False)
    assert "warning" not in json.loads(eco("status", "-p", project)[1])


def test_status_no_warning_in_a_plain_terminal(project, eco, monkeypatch):
    eco("coder", "deepseek", "-p", project)
    monkeypatch.delenv("CLAUDECODE", raising=False)
    monkeypatch.delenv("ANTHROPIC_BASE_URL", raising=False)
    assert "warning" not in json.loads(eco("status", "-p", project)[1])
