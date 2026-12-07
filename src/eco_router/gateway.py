"""Start/stop/status for the local LiteLLM gateway."""
import os
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from . import config


def home() -> Path:
    p = Path(os.environ.get("ECO_ROUTER_HOME") or Path.home() / ".local" / "state" / "eco-router")
    p.mkdir(parents=True, exist_ok=True)
    return p


def is_up(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health/liveliness", timeout=2):
            return True
    except OSError:
        return False


def env_file() -> Path:
    return Path(os.environ.get("ECO_ENV_FILE") or Path.home() / ".config" / "eco-router" / "env")


def _env_file_vars() -> dict:
    """Keys (AWS_BEARER_TOKEN_BEDROCK, DEEPSEEK_API_KEY) from the env file, never from the repo."""
    p = env_file()
    out = {}
    if p.exists():
        for line in p.read_text().splitlines():
            line = line.strip().removeprefix("export ")
            if "=" in line and not line.startswith("#"):
                k, _, v = line.partition("=")
                out[k.strip()] = v.strip().strip("'\"")
    return out


KEY_VARS = {"ergo": "AWS_BEARER_TOKEN_BEDROCK", "deepseek": "DEEPSEEK_API_KEY"}


def key_report() -> dict:
    """Which backends have credentials. Names only; secret values never leave this module."""
    have = {**_env_file_vars(), **os.environ}
    return {"haiku": True, **{b: bool(have.get(v)) for b, v in KEY_VARS.items()}}


def start(port: int, cfg: Path | None, wait: int = 180) -> int:
    if is_up(port):
        print(f"already running on :{port}")
        return 0
    h = home()
    if cfg is None:
        cfg = h / "litellm.yaml"
        cfg.write_text(config.render())
    log = h / "gateway.log"
    env = {**_env_file_vars(), **os.environ}
    with open(log, "ab") as lf:
        proc = subprocess.Popen(
            ["uv", "tool", "run", "--from", "litellm[proxy]", "litellm", "--config", str(cfg),
             "--host", "127.0.0.1", "--port", str(port)],
            stdout=lf, stderr=lf, env=env, start_new_session=True)
    (h / f"gateway-{port}.pid").write_text(str(proc.pid))
    for _ in range(wait):
        if is_up(port):
            print(f"up on :{port}")
            return 0
        if proc.poll() is not None:
            print(f"eco: gateway exited; see {log}", file=sys.stderr)
            return 1
        time.sleep(1)
    print(f"eco: gateway not up after {wait}s; see {log}", file=sys.stderr)
    return 1


def stop(port: int) -> int:
    pidf = home() / f"gateway-{port}.pid"
    if pidf.exists():
        try:
            os.killpg(int(pidf.read_text()), signal.SIGTERM)
        except (ProcessLookupError, PermissionError, ValueError):
            pass
        pidf.unlink(missing_ok=True)
        for _ in range(20):
            if not is_up(port):
                break
            time.sleep(0.5)
    print("stopped")
    return 0


def status(port: int) -> int:
    up = is_up(port)
    print(f"up on :{port}" if up else "down")
    return 0 if up else 1
