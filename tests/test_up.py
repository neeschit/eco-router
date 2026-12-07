"""`eco up` / `eco down`: one command to start the gateway and say which backends are usable."""
import json
import socket

import pytest

from eco_router import gateway
from eco_router.cli import main


def unverify_backend(home, backend="deepseek"):
    p = home / "verified.json"
    data = json.loads(p.read_text())
    data.pop(backend, None)
    p.write_text(json.dumps(data))


def test_key_report_reads_env_file_and_environment(tmp_path, monkeypatch):
    f = tmp_path / "env"
    f.write_text("export DEEPSEEK_API_KEY='abc'\n# comment\n")
    monkeypatch.setenv("ECO_ENV_FILE", str(f))
    monkeypatch.delenv("AWS_BEARER_TOKEN_BEDROCK", raising=False)
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    assert gateway.key_report() == {"haiku": True, "ergo": False, "deepseek": True}
    monkeypatch.setenv("AWS_BEARER_TOKEN_BEDROCK", "x")
    assert gateway.key_report()["ergo"] is True


def test_key_report_never_contains_secret_values(tmp_path, monkeypatch):
    f = tmp_path / "env"
    f.write_text("DEEPSEEK_API_KEY=supersecret\n")
    monkeypatch.setenv("ECO_ENV_FILE", str(f))
    assert "supersecret" not in repr(gateway.key_report())


def test_up_with_unverified_deepseek_says_verify_first(project, eco, eco_home, monkeypatch, capsys):
    monkeypatch.setattr(gateway, "start", lambda *a, **k: 0)
    assert eco("coder", "-p", project)[0] == 0      # a configured project must not hide the hint
    unverify_backend(eco_home)
    bare = project / "bare"
    bare.mkdir()
    for cwd in (bare, project):
        monkeypatch.chdir(cwd)
        assert main(["up"]) == 0
        out = capsys.readouterr().out
        assert "eco verify deepseek" in out and "eco coder -p <project>" in out


def test_up_with_verified_deepseek_says_start_coding(project, eco, monkeypatch, capsys):
    monkeypatch.setattr(gateway, "start", lambda *a, **k: 0)
    assert eco("coder", "-p", project)[0] == 0      # a configured project adds no second hint
    bare = project / "bare"
    bare.mkdir()
    for cwd in (bare, project):
        monkeypatch.chdir(cwd)
        assert main(["up"]) == 0
        out = capsys.readouterr().out
        assert "eco coder -p <project>" in out and "eco verify" not in out


@pytest.mark.integration
def test_up_starts_without_keys_names_missing_backends_and_down_stops(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("ECO_ENV_FILE", str(tmp_path / "none"))
    for k in ("AWS_BEARER_TOKEN_BEDROCK", "DEEPSEEK_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
    try:
        assert main(["up", "--port", str(port)]) == 0
        out = capsys.readouterr().out
        assert f"up on :{port}" in out
        assert "ergo" in out and "no key" in out and "eco keys create" in out
        assert "deepseek" in out and "DEEPSEEK_API_KEY" in out
        assert main(["up", "--port", str(port)]) == 0                     # idempotent
        assert "already running" in capsys.readouterr().out
    finally:
        assert main(["down", "--port", str(port)]) == 0
    assert main(["gateway", "status", "--port", str(port)]) == 1
