import json
import os
import stat

import pytest

from eco_router.config import GATEWAY_URL


@pytest.fixture
def fake_claude(tmp_path, monkeypatch):
    """A `claude` on PATH that records its args, cwd and routing env, then prints OK."""
    bindir, rec = tmp_path / "bin", tmp_path / "rec.json"
    bindir.mkdir()
    exe = bindir / "claude"
    exe.write_text("#!/usr/bin/env python3\nimport json,os,sys\n"
                   f"json.dump({{'argv':sys.argv[1:],'cwd':os.getcwd(),'url':os.environ.get('ANTHROPIC_BASE_URL'),"
                   "'headers':os.environ.get('ANTHROPIC_CUSTOM_HEADERS')},"
                   f"open({str(rec)!r},'w'))\nprint('OK')\n")
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://api.anthropic.com")   # what the desktop app pins
    return lambda: json.loads(rec.read_text())


def test_run_routes_the_agent_through_the_gateway(project, eco, fake_claude, capsys):
    eco("coder", "deepseek", "-p", project)
    rc, out, _ = eco("run", "coder", "-p", project, "--brief", "Reply OK")
    r = fake_claude()
    assert rc == 0 and "OK" in out
    assert r["url"] == GATEWAY_URL and "x-litellm-tags: deepseek" in r["headers"]
    assert r["cwd"] == str(project)
    assert "eco-team:coder" in r["argv"] and "Reply OK" in r["argv"]


def test_run_reads_the_brief_from_a_file(project, eco, fake_claude, tmp_path):
    eco("coder", "ergo", "-p", project)
    f = tmp_path / "brief.md"; f.write_text("Worktree: /x\nDo the thing")
    assert eco("run", "engine-coder", "-p", project, "--brief-file", f)[0] == 0
    assert "Do the thing" in " ".join(fake_claude()["argv"])


def test_run_refuses_when_no_coder_backend(project, eco, fake_claude):
    rc, _, err = eco("run", "coder", "-p", project, "--brief", "x")
    assert rc == 2 and "eco coder" in err


def test_run_falls_back_to_haiku_for_an_unverified_backend(project, eco, fake_claude, eco_home):
    eco("coder", "ergo", "-p", project)
    (eco_home / "verified.json").write_text("{}")
    rc, _, err = eco("run", "coder", "-p", project, "--brief", "x")
    assert rc == 0, err
    assert "x-litellm-tags: haiku" in fake_claude()["headers"]
    assert "ergo not usable" in err and "using haiku" in err and "eco verify ergo" in err
