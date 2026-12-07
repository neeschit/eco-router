"""Per-project switch: <project>/.claude/settings.local.json + eco.json."""
import json
import os
import shlex
import subprocess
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


PLUGIN_ID = "eco-team@eco-router"


def main_root(project: Path) -> Path | None:
    """The main checkout when `project` is a linked git worktree, else None."""
    try:
        r = subprocess.run(["git", "-C", str(project), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                           capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    common = Path(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip() else None
    if common and common.name == ".git" and common.parent.resolve() != project.resolve():
        return common.parent
    return None


def state(project: Path) -> dict:
    """This path's own mode, else the main checkout's (desktop sessions run in worktrees)."""
    own = paths(project)[1]
    if own.exists():
        return _read(own, {})
    root = main_root(project)
    if root and paths(root)[1].exists():
        return _read(paths(root)[1], {})
    return {"coder": None, "orch": None}


def with_fallback(coder: str | None) -> tuple[str | None, str | None]:
    """The backend that will actually run, and why it fell back (None when it did not)."""
    if not coder:
        return None, None
    why = verify.problem(coder)
    return ("haiku", why) if why else (coder, None)


def effective_coder(project: Path) -> tuple[str | None, str | None]:
    """This project's coder backend that will actually run, and why it fell back."""
    return with_fallback(state(project).get("coder"))


def fallback_notice(coder: str, reason: str) -> str:
    return (f"eco: {coder} not usable ({reason}); using haiku. "
            f"Run `eco verify {coder}`, then `eco coder -p <project>` to switch back.")


def _is_eco_hook(entry: dict) -> bool:
    return any(HOOK_MARK in h.get("command", "") for h in entry.get("hooks", []))


def _strip(settings: dict) -> None:
    env = settings.get("env", {})
    for k in ("ANTHROPIC_BASE_URL", "ANTHROPIC_CUSTOM_HEADERS", "CLAUDE_CODE_ENABLE_GATEWAY_MODEL_DISCOVERY"):
        env.pop(k, None)
    plugins = settings.get("enabledPlugins", {})
    plugins.pop(PLUGIN_ID, None)
    if not plugins:
        settings.pop("enabledPlugins", None)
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
    settings.setdefault("enabledPlugins", {})[PLUGIN_ID] = True     # travels with the settings file into worktrees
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


def warning(project: Path) -> str | None:
    """Eco is switched on for the project, but this session is not routed through the gateway
    (Claude Code reads settings env at startup, so it was opened before the switch)."""
    st = state(project)
    in_session = os.environ.get("CLAUDECODE") == "1"      # a plain terminal is not a session
    if in_session and (st["coder"] or st["orch"]) and os.environ.get("ANTHROPIC_BASE_URL") != GATEWAY_URL:
        return ("This session is not routed through the gateway (it started before eco was switched on, or the "
                "desktop app pinned ANTHROPIC_BASE_URL), so the Agent tool cannot reach eco models: dispatching "
                "eco-team agents that way fails with a 404. Run them with `eco run <agent> -p <worktree> "
                "--brief-file <file>` instead, or open a new session from a terminal.")
    return None
