"""`eco install`: add the marketplace and plugin for the user, or write a shared project prompt."""
import json
import os
import stat

import pytest

ADD = ["plugin", "marketplace", "add", "neeschit/eco-router"]
LIST = ["plugin", "marketplace", "list"]
INSTALL = ["plugin", "install", "eco-team@eco-router"]


@pytest.fixture
def fake_claude(tmp_path, monkeypatch):
    """A `claude` on PATH that really records and answers the plugin subcommands.

    The marketplace add leaves a marker, so a later `marketplace list` reports it as added.
    """
    bindir, log = tmp_path / "bin", tmp_path / "calls.jsonl"
    marker, scenario = tmp_path / "marketplace-added", tmp_path / "scenario.json"
    bindir.mkdir()
    scenario.write_text("{}")
    exe = bindir / "claude"
    exe.write_text(
        "#!/usr/bin/env python3\n"
        "import json, os, sys\n"
        "args = sys.argv[1:]\n"
        f"log, marker, scenario = {str(log)!r}, {str(marker)!r}, {str(scenario)!r}\n"
        "with open(log, 'a') as f: f.write(json.dumps(args) + '\\n')\n"
        "cfg = json.load(open(scenario))\n"
        "if args == ['plugin', 'marketplace', 'list']:\n"
        "    print('eco-router' if os.path.exists(marker) or cfg.get('listed') else '')\n"
        "    sys.exit(cfg.get('list_rc', 0))\n"
        "if args == ['plugin', 'marketplace', 'add', 'neeschit/eco-router']:\n"
        "    if cfg.get('add_rc', 0) == 0: open(marker, 'w').write('1')\n"
        "    sys.stderr.write(cfg.get('add_stderr', ''))\n"
        "    sys.exit(cfg.get('add_rc', 0))\n"
        "if args == ['plugin', 'install', 'eco-team@eco-router']:\n"
        "    sys.stderr.write(cfg.get('install_stderr', ''))\n"
        "    sys.exit(cfg.get('install_rc', 0))\n"
        "sys.exit(0)\n")
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")

    class Fake:
        def calls(self):
            return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []

        def scenario(self, **cfg):
            scenario.write_text(json.dumps(cfg))

    return Fake()


def shared(project):
    p = project / ".claude" / "settings.json"
    return json.loads(p.read_text()) if p.exists() else None


def test_install_adds_the_marketplace_then_installs_the_plugin(project, eco, fake_claude):
    rc, _, err = eco("install")
    assert rc == 0, err
    calls = fake_claude.calls()
    assert LIST in calls and ADD in calls and INSTALL in calls
    assert calls.index(ADD) < calls.index(INSTALL)


def test_install_skips_the_marketplace_when_it_is_already_listed(project, eco, fake_claude):
    fake_claude.scenario(listed=True)
    assert eco("install")[0] == 0
    calls = fake_claude.calls()
    assert LIST in calls and INSTALL in calls and ADD not in calls


def test_install_twice_adds_the_marketplace_only_once(project, eco, fake_claude):
    assert eco("install")[0] == 0
    assert eco("install")[0] == 0
    calls = fake_claude.calls()
    assert calls.count(ADD) == 1 and INSTALL in calls


def test_install_without_claude_on_path_says_so(eco, tmp_path, monkeypatch):
    empty = tmp_path / "empty-bin"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    rc, _, err = eco("install")
    assert rc != 0 and "claude" in err and "PATH" in err


def test_install_reports_a_failed_plugin_install(project, eco, fake_claude):
    fake_claude.scenario(install_rc=1, install_stderr="no such plugin")
    rc, _, err = eco("install")
    assert rc != 0 and "eco-team@eco-router" in err and "no such plugin" in err


def test_shared_install_writes_the_marketplace_and_plugin_and_keeps_other_keys(project, eco, fake_claude):
    p = project / ".claude" / "settings.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"permissions": {"allow": ["Read"]}, "enabledPlugins": {"other@x": True}}))
    rc, _, err = eco("install", "--project", project, "--shared")
    assert rc == 0, err
    s = shared(project)
    assert s["extraKnownMarketplaces"]["eco-router"]["source"] == {
        "source": "github", "repo": "neeschit/eco-router"}
    assert s["enabledPlugins"]["eco-team@eco-router"] is True
    assert s["enabledPlugins"]["other@x"] is True and s["permissions"] == {"allow": ["Read"]}
    assert fake_claude.calls() == []


def test_shared_install_is_idempotent(project, eco, fake_claude):
    assert eco("install", "--project", project, "--shared")[0] == 0
    first = (project / ".claude" / "settings.json").read_text()
    assert eco("install", "--project", project, "--shared")[0] == 0
    assert (project / ".claude" / "settings.json").read_text() == first


def test_shared_install_writes_only_inside_the_given_project(project, eco, tmp_path_factory, monkeypatch):
    elsewhere = tmp_path_factory.mktemp("elsewhere")
    monkeypatch.chdir(elsewhere)
    assert eco("install", "--project", project, "--shared")[0] == 0
    assert (project / ".claude" / "settings.json").exists()
    assert list(elsewhere.iterdir()) == []


def test_shared_install_leaves_invalid_json_alone(project, eco):
    p = project / ".claude" / "settings.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("{ not json")
    rc, _, err = eco("install", "--project", project, "--shared")
    assert rc == 2 and "not valid JSON" in err
    assert p.read_text() == "{ not json"
