"""Make the eco-team plugin available: install it for the user, or write a project prompt."""
import json
import subprocess
import sys
from pathlib import Path

MARKETPLACE = "eco-router"
MARKETPLACE_REPO = "neeschit/eco-router"
PLUGIN = "eco-team@eco-router"
OWNER = {"name": "neeschit"}
SHARED_MARKETPLACE = {"source": {"source": "github", "repo": MARKETPLACE_REPO}}


def _claude(*args: str) -> subprocess.CompletedProcess:
    """Run the Claude Code CLI; the one seam tests replace to fake the subprocess calls."""
    return subprocess.run(["claude", *args], capture_output=True, text=True)


def user() -> int:
    """`eco install`: add the marketplace when missing, then install the plugin for this user."""
    try:
        listed = _claude("plugin", "marketplace", "list")
    except FileNotFoundError:
        print("eco: the `claude` CLI is not on PATH; install Claude Code, then run `eco install` again",
              file=sys.stderr)
        return 2
    if listed.returncode == 0 and MARKETPLACE in listed.stdout:
        print(f"{MARKETPLACE} marketplace already added")
    else:
        r = _claude("plugin", "marketplace", "add", MARKETPLACE_REPO)
        if r.returncode != 0:
            print(f"eco: could not add the {MARKETPLACE} marketplace: {r.stderr.strip()}", file=sys.stderr)
            return 1
        print(f"added the {MARKETPLACE} marketplace ({MARKETPLACE_REPO})")
    r = _claude("plugin", "install", PLUGIN)
    if r.returncode != 0:
        print(f"eco: could not install {PLUGIN}: {r.stderr.strip()}", file=sys.stderr)
        return 1
    print(f"installed {PLUGIN}")
    return 0


def shared(project: Path) -> int:
    """`eco install --shared`: write P/.claude/settings.json so Claude Code prompts the project's users."""
    p = project / ".claude" / "settings.json"
    if p.exists():
        try:
            settings = json.loads(p.read_text())
        except json.JSONDecodeError as e:
            print(f"eco: {p} is not valid JSON ({e}); not touching it", file=sys.stderr)
            return 2
        if not isinstance(settings, dict):
            print(f"eco: {p} is not a JSON object; not touching it", file=sys.stderr)
            return 2
    else:
        settings = {}
    marketplaces = settings.setdefault("extraKnownMarketplaces", {})
    plugins = settings.setdefault("enabledPlugins", {})
    if not isinstance(marketplaces, dict) or not isinstance(plugins, dict):
        print(f"eco: {p} has non-object extraKnownMarketplaces or enabledPlugins; not touching it", file=sys.stderr)
        return 2
    marketplaces[MARKETPLACE] = SHARED_MARKETPLACE
    plugins[PLUGIN] = True
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(settings, indent=2) + "\n")
    print(f"wrote {p}: commit it so everyone who opens the project is prompted to install {PLUGIN}")
    return 0
