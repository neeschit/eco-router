"""`eco up` / `eco down`: one command to start the gateway and say which backends are usable."""
import socket

import pytest

from eco_router import gateway
from eco_router.cli import main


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


def test_up_with_no_coder_points_at_deepseek_verification_first(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(gateway, "start", lambda *a, **k: 0)
    monkeypatch.chdir(tmp_path)
    assert main(["up"]) == 0
    out = capsys.readouterr().out
    assert "eco verify deepseek" in out and "eco coder -p <project>" in out


def test_up_with_a_coder_set_prints_no_next_step(project, eco, monkeypatch, capsys):
    assert eco("coder", "-p", project)[0] == 0
    monkeypatch.setattr(gateway, "start", lambda *a, **k: 0)
    monkeypatch.chdir(project)
    assert main(["up"]) == 0
    out = capsys.readouterr().out
    assert "eco verify deepseek" not in out and "eco coder -p <project>" not in out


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
