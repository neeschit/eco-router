"""Desktop-app sessions run in git worktrees: eco state must follow the repo, not the path."""
import json
import subprocess

import pytest

from conftest import settings


def git(*args, cwd):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=cwd, check=True,
                   capture_output=True)


@pytest.fixture
def repo(tmp_path):
    main = tmp_path / "main"
    (main / ".claude" / "agents").mkdir(parents=True)
    (main / "f.txt").write_text("x")
    git("init", "-q", "-b", "main", cwd=main)
    git("add", "-A", cwd=main)
    git("commit", "-q", "-m", "init", cwd=main)
    wt = tmp_path / "wt"
    git("worktree", "add", "-q", str(wt), "-b", "feature", cwd=main)
    return main, wt


def status(eco, p):
    return json.loads(eco("status", "-p", p)[1])


def test_worktree_reads_the_main_checkouts_mode(repo, eco):
    main, wt = repo
    eco("coder", "ergo", "-p", main)
    assert status(eco, wt)["coder"] == "ergo"


def test_worktrees_own_mode_wins_and_does_not_touch_main(repo, eco):
    main, wt = repo
    eco("coder", "ergo", "-p", main); eco("coder", "haiku", "-p", wt)
    assert status(eco, wt)["coder"] == "haiku" and status(eco, main)["coder"] == "ergo"


def test_session_start_hook_works_in_a_worktree(repo, eco):
    main, wt = repo
    eco("coder", "deepseek", "-p", main)
    rc, out, _ = eco("hook", "session-start", "-p", wt)
    assert rc == 0 and "ECO MODE" in json.loads(out)["hookSpecificOutput"]["additionalContext"]


def test_a_plain_directory_is_unaffected(project, eco):
    assert status(eco, project)["coder"] is None


def test_switching_on_enables_the_plugin_in_the_same_settings_file(project, eco):
    p = project / ".claude" / "settings.local.json"
    p.write_text(json.dumps({"enabledPlugins": {"other@x": True}}))
    eco("coder", "haiku", "-p", project)
    assert settings(project)["enabledPlugins"] == {"other@x": True, "eco-team@eco-router": True}


def test_off_removes_only_the_eco_plugin_entry(project, eco):
    eco("coder", "haiku", "-p", project)
    assert eco("off", "-p", project)[0] == 0
    assert settings(project) == {}
    p = project / ".claude" / "settings.local.json"
    p.write_text(json.dumps({"enabledPlugins": {"other@x": True}}))
    eco("coder", "haiku", "-p", project); eco("off", "-p", project)
    assert settings(project) == {"enabledPlugins": {"other@x": True}}
