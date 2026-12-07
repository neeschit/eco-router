"""Per-project switch: <project>/.claude/settings.local.json + eco.json."""
import json
import shlex
import sys
from pathlib import Path

from . import verify
from .config import BACKENDS, GATEWAY_URL, MASTER_KEY, ORCH_MODELS

KEY_HDR = f"x-litellm-api-key: Bearer {MASTER_KEY}"
HOOK_MARK = "eco_router hook session-start"


class Refused(Exception):
    pass


def _read(p: Path, default):
    return json.loads(p.read_text()) if p.exists() else default


def _write(p: Path, data) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2) + "\n")


def paths(project: Path):
    return project / ".claude" / "settings.local.json", project / ".claude" / "eco.json"


def state(project: Path) -> dict:
    return _read(paths(project)[1], {"coder": None, "orch": None})


def _is_eco_hook(entry: dict) -> bool:
    return any(HOOK_MARK in h.get("command", "") for h in entry.get("hooks", []))


def _strip(settings: dict) -> None:
    env = settings.get("env", {})
    for k in ("ANTHROPIC_BASE_URL", "ANTHROPIC_CUSTOM_HEADERS", "CLAUDE_CODE_ENABLE_GATEWAY_MODEL_DISCOVERY"):
        env.pop(k, None)
    if str(env.get("ANTHROPIC_MODEL", "")).startswith("claude-eco-"):
        del env["ANTHROPIC_MODEL"]
    if not env:
        settings.pop("env", None)
    ss = [e for e in settings.get("hooks", {}).get("SessionStart", []) if not _is_eco_hook(e)]
    if ss:
        settings["hooks"]["SessionStart"] = ss
    else:
        settings.get("hooks", {}).pop("SessionStart", None)
        if not settings.get("hooks"):
            settings.pop("hooks", None)


def _check_foreign(env: dict) -> None:
    base, hdr = env.get("ANTHROPIC_BASE_URL"), env.get("ANTHROPIC_CUSTOM_HEADERS")
    if base is not None and base != GATEWAY_URL:
        raise Refused("ANTHROPIC_BASE_URL is already set to something else; not overwriting")
    if hdr is not None and not hdr.startswith(KEY_HDR):
        raise Refused("ANTHROPIC_CUSTOM_HEADERS is already set to something else; not overwriting")


def apply(project: Path, coder=..., orch=..., force: bool = False) -> None:
    """Set coder and/or orch (None = off; ... = leave as is)."""
    if coder is not ... and coder not in (None, *BACKENDS):
        raise Refused(f"unknown coder backend {coder!r}; choose from {', '.join(BACKENDS)} or off")
    if orch is not ... and orch not in (None, *ORCH_MODELS):
        raise Refused(f"unknown orchestrator model {orch!r}; choose from {', '.join(ORCH_MODELS)} or off")
    if not force:
        wanted = [coder] if coder not in (..., None) else []
        wanted += [verify.ORCH_BACKEND[orch]] if orch not in (..., None) else []
        for backend in wanted:
            why = verify.problem(backend)
            if why:
                raise Refused(why)
    sp, ep = paths(project)
    settings, st = _read(sp, {}), state(project)
    _check_foreign(settings.get("env", {}))
    if coder is not ...:
        st["coder"] = coder
    if orch is not ...:
        st["orch"] = orch
    _strip(settings)
    if st["coder"] is None and st["orch"] is None:
        if sp.exists():
            _write(sp, settings)
        ep.unlink(missing_ok=True)
        return
    env = settings.setdefault("env", {})
    env["ANTHROPIC_BASE_URL"] = GATEWAY_URL
    env["ANTHROPIC_CUSTOM_HEADERS"] = KEY_HDR + (f"\nx-litellm-tags: {st['coder']}" if st["coder"] else "")
    env["CLAUDE_CODE_ENABLE_GATEWAY_MODEL_DISCOVERY"] = "1"
    if st["orch"]:
        env["ANTHROPIC_MODEL"] = f"claude-eco-{st['orch']}"
    cmd = f"{shlex.quote(sys.executable)} -m eco_router hook session-start -p {shlex.quote(str(project))}"
    settings.setdefault("hooks", {}).setdefault("SessionStart", []).append(
        {"hooks": [{"type": "command", "command": cmd}]})
    _write(sp, settings)
    _write(ep, st)
