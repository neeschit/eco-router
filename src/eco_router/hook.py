"""SessionStart hook: tell the orchestrator which eco agents to dispatch."""
import json
from pathlib import Path

from .agents import DEFAULT_AGENTS, agents_dir
from .project import state, warning


def context(project: Path) -> str | None:
    st = state(project)
    if not (st["coder"] or st["orch"]):
        return None
    lines = ["ECO MODE is on (extra-capacity routing through the local eco-router gateway)."]
    if st["orch"]:
        lines.append(f"Orchestrator model: claude-eco-{st['orch']}.")
    if st["coder"]:
        pairs = [f"{n} -> eco-{n}" for n in DEFAULT_AGENTS if (agents_dir(project) / f"eco-{n}.md").exists()]
        lines.append(f"Coder backend: {st['coder']}. When delegating, dispatch the eco agent instead of the "
                     "Claude original (same brief, same rules): " + "; ".join(pairs) + ".")
        lines.append("If an eco agent fails, report it and stop; do not fall back to the Claude agent unprompted.")
    if (w := warning(project)):
        lines.append("WARNING: " + w)
    return "\n".join(lines)


def run(project: Path) -> str:
    c = context(project)
    if c is None:
        return ""
    return json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": c}})
