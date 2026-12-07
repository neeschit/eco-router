"""`eco run`: run one eco-team agent in a headless `claude` that is pointed at the gateway.

The Claude desktop app pins ANTHROPIC_BASE_URL for its sessions, so eco agents dispatched from inside it
cannot reach the gateway. A child process we start ourselves can, whatever the parent session uses."""
import os
import subprocess
import sys
from pathlib import Path

from .config import GATEWAY_URL, MASTER_KEY
from .project import effective_coder, fallback_notice, state

PLUGIN_AGENT_PREFIX = "eco-team:"


def run(project: Path, agent: str, brief: str, permission_mode: str, allowed_tools: str) -> int:
    coder, reason = effective_coder(project)
    if not coder:
        print("eco: no coder backend; run `eco coder <backend>` first", file=sys.stderr)
        return 2
    if reason:
        print(fallback_notice(state(project)["coder"], reason), file=sys.stderr)
    env = dict(os.environ)
    env["ANTHROPIC_BASE_URL"] = GATEWAY_URL
    env["ANTHROPIC_CUSTOM_HEADERS"] = f"x-litellm-api-key: Bearer {MASTER_KEY}\nx-litellm-tags: {coder}"
    cmd = ["claude", "-p", brief, "--agent", PLUGIN_AGENT_PREFIX + agent,
           "--permission-mode", permission_mode, "--allowed-tools", allowed_tools]
    r = subprocess.run(cmd, cwd=project, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    sys.stdout.write(r.stdout)
    sys.stderr.write(r.stderr)
    return r.returncode
