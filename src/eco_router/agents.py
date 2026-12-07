"""Generate eco-<name>.md agents from originals: only name, description and model differ."""
import json
import re
import sys
from pathlib import Path

DEFAULT_AGENTS = ("coder", "engine-coder", "cheaper-branch-reviewer", "diff-reviewer",
                  "easy-plan-writer", "plan-writer")
TIER = {"low": "low", "medium": "medium", "high": "high", "xhigh": "high", "max": "high"}


def agents_dir(project: Path) -> Path:
    return project / ".claude" / "agents"


def _plain(raw: str) -> str:
    """The text of a frontmatter value, whether it was written plain, 'single' or "double" quoted."""
    if raw.startswith('"') and raw.endswith('"') and len(raw) > 1:
        try:
            return json.loads(raw)
        except ValueError:
            return raw[1:-1]
    if raw.startswith("'") and raw.endswith("'") and len(raw) > 1:
        return raw[1:-1].replace("''", "'")
    return raw


def generate(text: str) -> str | None:
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        return None
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end is None:
        return None
    effort = None
    for l in lines[1:end]:
        m = re.match(r"effort:\s*(\S+)", l)
        if m:
            effort = m.group(1)
    tier = TIER.get(effort or "", "medium")
    out, seen_model = [], False
    for i, l in enumerate(lines):
        if 0 < i < end:
            if re.match(r"name:\s", l):
                l = re.sub(r"name:\s*(\S+)", r"name: eco-\1", l, count=1)
            elif re.match(r"description:\s", l):
                l = "description: " + json.dumps("[eco] " + _plain(l.split(":", 1)[1].strip()), ensure_ascii=False) + "\n"
            elif re.match(r"model:\s", l):
                seen_model, l = True, f"model: eco-{tier}\n"
        out.append(l)
    return "".join(out) if seen_model else None


def sync(project: Path, names, check: bool) -> int:
    d, stale = agents_dir(project), []
    for n in names:
        src = d / f"{n}.md"
        if not src.exists():
            print(f"eco: agent {n!r} not found in {d}; skipped", file=sys.stderr)
            continue
        want = generate(src.read_text())
        if want is None:
            print(f"eco: agent {n!r} has no model: frontmatter; skipped", file=sys.stderr)
            continue
        dst = d / f"eco-{n}.md"
        if not dst.exists() or dst.read_text() != want:
            stale.append(n)
            if not check:
                dst.write_text(want)
    if check and stale:
        print("stale: " + ", ".join(stale))
        return 1
    return 0
