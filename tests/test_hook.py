import json
import subprocess

from conftest import settings


def ctx(eco, project):
    rc, out, _ = eco("hook", "session-start", "-p", project)
    assert rc == 0
    return json.loads(out)["hookSpecificOutput"]["additionalContext"] if out.strip() else None


def test_silent_when_off(project, eco):
    assert ctx(eco, project) is None


def test_context_names_backend_and_dispatch_map(project, eco):
    eco("agents", "sync", "-p", project); eco("coder", "ergo", "-p", project)
    c = ctx(eco, project)
    assert "ECO MODE" in c and "ergo" in c
    assert "coder -> eco-coder" in c and "test-coder -> eco-test-coder" in c
    assert "plan-writer" not in c
    assert "architect -> " not in c


def test_context_names_haiku_and_the_fallback_when_the_coder_is_unusable(project, eco, eco_home):
    eco("agents", "sync", "-p", project); eco("coder", "ergo", "-p", project)
    (eco_home / "verified.json").write_text("{}")
    c = ctx(eco, project)
    assert "Coder backend: haiku" in c and "coder -> eco-coder" in c
    assert "Fallback: ergo is not usable" in c and "`Co-Authored-By: Claude Haiku`" in c


def test_context_has_no_fallback_line_when_the_coder_is_usable(project, eco):
    eco("agents", "sync", "-p", project); eco("coder", "ergo", "-p", project)
    c = ctx(eco, project)
    assert "Coder backend: ergo" in c and "Fallback:" not in c


def test_orchestrator_noted(project, eco):
    eco("orch", "deepseek-pro", "-p", project)
    assert "deepseek-pro" in ctx(eco, project)


def test_hook_installed_and_removed(project, eco):
    eco("coder", "ergo", "-p", project)
    hooks = settings(project)["hooks"]["SessionStart"]
    cmd = hooks[0]["hooks"][0]["command"]
    assert "hook session-start" in cmd and str(project) in cmd
    eco("coder", "ergo", "-p", project)                       # idempotent: still one entry
    assert len(settings(project)["hooks"]["SessionStart"]) == 1
    eco("off", "-p", project)
    assert "hooks" not in settings(project)


def test_foreign_hooks_survive_off(project, eco):
    p = project / ".claude" / "settings.local.json"
    p.write_text(json.dumps({"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "echo hi"}]}]}}))
    eco("coder", "ergo", "-p", project)
    assert len(settings(project)["hooks"]["SessionStart"]) == 2
    eco("off", "-p", project)
    assert settings(project)["hooks"]["SessionStart"][0]["hooks"][0]["command"] == "echo hi"


def test_context_warns_when_session_not_on_gateway(project, eco, monkeypatch):
    eco("coder", "ergo", "-p", project)
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.delenv("ANTHROPIC_BASE_URL", raising=False)
    assert "new session" in ctx(eco, project)
