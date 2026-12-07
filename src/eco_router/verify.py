"""Cache verification ledger: non-Claude backends are enabled only after a recent passing cache-test."""
import json
import time

from . import gateway
from .config import BACKENDS

MAX_AGE_DAYS = 14
ORCH_BACKEND = {"haiku": "haiku", "ergo": "ergo", "deepseek-flash": "deepseek", "deepseek-pro": "deepseek"}
EXEMPT = ("haiku",)          # Claude: native prompt caching on the subscription path


def _path():
    return gateway.home() / "verified.json"


def _load() -> dict:
    p = _path()
    return json.loads(p.read_text()) if p.exists() else {}


def record(backend: str, rep: dict) -> None:
    data = _load()
    if rep["passed"]:
        data[backend] = {"hit_rate": rep["hit_rate"], "at": time.time()}
    else:
        data.pop(backend, None)
    _path().write_text(json.dumps(data, indent=2) + "\n")


def problem(backend: str) -> str | None:
    """None when the backend may be enabled, else why not."""
    if backend in EXEMPT:
        return None
    entry = _load().get(backend)
    hint = f"run `eco verify {backend}` (or pass --force)"
    if not entry:
        return f"{backend} has not passed a cache test; {hint}"
    if time.time() - entry["at"] > MAX_AGE_DAYS * 86400:
        return f"{backend}'s cache verification expired (older than {MAX_AGE_DAYS} days); {hint}"
    return None


def status() -> dict:
    return {b: problem(b) is None for b in BACKENDS}


PRICES = {"ergo": (1.00, 3.00, 0.03, 1.25), "deepseek": (0.30, 1.20, 0.006, 0.30)}    # USD per 1M: in, out, hit, write
