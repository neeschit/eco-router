"""The eco-team plugin: the learning-is-fun agent team with eco models where it had Sonnet."""
import json
import os
import re
import subprocess
from pathlib import Path

import pytest
import yaml

from eco_router.agents import TIER

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "plugin"
TOOLS = {
    "architect": "Bash, Read, Write", "expert": "Bash, Read, Edit, Write, WebFetch, WebSearch",
    "test-coder": "Bash, Read, Edit, Write",
    "coder": "Bash, Read, Edit, Write", "engine-coder": "Bash, Read, Edit, Write",
    "cheaper-branch-reviewer": "Bash, Read, Edit, Write", "diff-reviewer": "Bash, Read",
    "researcher": "Bash, Read, Write, WebFetch, WebSearch", "ops": "Bash, Read, Edit, Write"}
EFFORT = {"architect": "xhigh", "expert": "max", "test-coder": "high",
          "coder": "low", "engine-coder": "medium", "cheaper-branch-reviewer": "high",
          "diff-reviewer": "low", "researcher": "high", "ops": "high"}
FIXED = {"architect": "opus", "expert": "opus", "ops": "haiku"}
ALLOWED_KEYS = {"name", "description", "model", "effort", "tools", "disallowedTools", "maxTurns", "skills",
                "memory", "background", "color", "isolation", "omitClaudeMd"}   # plugin agents: no hooks/mcpServers/permissionMode


def front(name):
    text = (PLUGIN / "agents" / f"{name}.md").read_text()
    return yaml.safe_load(text.split("---")[1]), text


def test_manifest_and_marketplace():
    m = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text())
    assert m["name"] == "eco-team" and m["description"]
    mk = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text())
    assert [(p["name"], p["source"]) for p in mk["plugins"]] == [("eco-team", "./plugin")]


def test_same_team_as_learning_is_fun_main():
    assert {p.stem for p in (PLUGIN / "agents").glob("*.md")} == set(TOOLS)


@pytest.mark.parametrize("name", TOOLS)
def test_model_is_eco_tier_where_it_was_sonnet(name):
    fm, text = front(name)
    want = FIXED.get(name) or f"eco-{TIER[EFFORT[name]]}"
    assert fm["model"] == want and fm["name"] == name
    assert "sonnet" not in text.lower()


@pytest.mark.parametrize("name", TOOLS)
def test_effort_and_tools_match_the_original_team(name):
    fm, _ = front(name)
    assert fm["effort"] == EFFORT[name] and fm["tools"] == TOOLS[name]


@pytest.mark.parametrize("name", TOOLS)
def test_only_plugin_safe_frontmatter(name):
    fm, text = front(name)
    assert set(fm) <= ALLOWED_KEYS and "cacheTtl" not in text


@pytest.mark.parametrize("name", TOOLS)
def test_agent_checks_where_it_is_and_reads_narrowly(name):
    _, text = front(name)
    assert "`Worktree:`" in text and "Read narrowly" in text


def test_no_project_specific_leftovers():
    blob = "".join(p.read_text() for p in PLUGIN.rglob("*") if p.is_file()).lower()
    for bad in ("pnpm", "playwright", "lint-baseline", "learning-is-fun", "docs/plans", "template.md"):
        assert bad not in blob, bad


def test_session_start_hook_injects_the_doctrine():
    hooks = json.loads((PLUGIN / "hooks" / "hooks.json").read_text())["hooks"]["SessionStart"]
    cmd = hooks[0]["hooks"][0]["command"]
    out = subprocess.run(cmd, shell=True, capture_output=True, text=True,
                         env={**os.environ, "CLAUDE_PLUGIN_ROOT": str(PLUGIN)})
    assert out.returncode == 0 and out.stdout == (PLUGIN / "ORCHESTRATOR.md").read_text()


def test_doctrine_makes_the_session_an_orchestrator():
    d = (PLUGIN / "ORCHESTRATOR.md").read_text()
    low = d.lower()
    for name in TOOLS:
        assert f"eco-team:{name}" in d, name
    assert "never writes code" in low
    assert "eco status" in d                                  # learns the backend from eco-router
    assert "superpowers" in low and "do not invoke" in low    # no superpowers skills
    assert "spec" in low and "no spec" in low                 # no spec documents
    assert "never pass" in low and "model" in low             # the agent name sets model and effort
    assert "never merge" in low
    assert "do not fall back" in low                          # eco agent failure: report, stop
    assert len(d.split()) < 900                               # read on every session start


def test_doctrine_reads_the_effective_backend_and_the_fallback():
    d = (PLUGIN / "ORCHESTRATOR.md").read_text()
    assert "`effective`" in d and "`fallback`" in d
    assert "haiku" in d and "problem" in d.lower()


def test_marketplace_owner_is_neeschit_and_still_lists_eco_team():
    mk = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text())
    assert mk["owner"]["name"] == "neeschit"
    assert [(p["name"], p["source"]) for p in mk["plugins"]] == [("eco-team", "./plugin")]


def test_readme_names_eco_install_and_the_shared_project_form():
    text = (ROOT / "README.md").read_text()
    assert "eco install" in text
    assert "eco install --project <dir> --shared" in text


def test_doctrine_names_trailers_per_backend():
    d = (PLUGIN / "ORCHESTRATOR.md").read_text()
    assert "Amazon Ergo 1.0" in d and "DeepSeek" in d and "Claude Haiku" in d


# ---- modes lifted from learning-is-fun, minus specs
SKILLS = {"build": {"architect", "engine-coder", "coder", "test-coder", "cheaper-branch-reviewer", "ops", "expert"},
          "fix": {"coder", "engine-coder", "diff-reviewer", "ops", "researcher", "expert"},
          "quick": {"coder", "ops"},
          "try": {"coder"}}


def skill(name):
    text = (PLUGIN / "skills" / name / "SKILL.md").read_text()
    _, fm, body = text.split("---", 2)
    return yaml.safe_load(fm), body


@pytest.mark.parametrize("name", SKILLS)
def test_skill_is_short_and_well_formed(name):
    fm, body = skill(name)
    assert fm["name"] == name and fm["description"].startswith("Use ")
    assert len(body.split()) <= 230
    assert f"Using the `eco-team:{name}` skill" in body


@pytest.mark.parametrize("name", SKILLS)
def test_skill_dispatches_only_known_agents_and_the_expected_ones(name):
    _, body = skill(name)
    named = {t for t in re.findall(r"`([a-z-]+)`", body) if t in TOOLS}
    assert SKILLS[name] <= named | {"expert", "researcher", "diff-reviewer"}
    assert named <= set(TOOLS)
    assert {"coder", "engine-coder"} & named or name in ("quick", "try")


@pytest.mark.parametrize("name", SKILLS)
def test_skill_uses_no_specs_and_no_superpowers(name):
    _, body = skill(name)
    low = body.lower()
    assert "spec-batch" not in low and "docs/specs" not in low and "invoke superpowers" not in low


def test_build_has_the_review_chain_in_order():
    _, body = skill("build")
    order = ["engine-coder", "test-coder", "cheaper-branch-reviewer", "architect", "ops"]
    idx = [body.index(f"`{a}`") for a in order]
    assert idx == sorted(idx)


def test_try_is_never_for_main_and_quick_stops_when_it_grows():
    assert "not for main" in skill("try")[1].lower() and "throwaway" in skill("try")[1].lower()
    assert "eco-team:build" in skill("quick")[1] and "eco-team:build" in skill("fix")[1]


def test_readme_verifies_deepseek_before_switching():
    text = (ROOT / "README.md").read_text()
    assert text.index("eco verify deepseek") < text.index("eco coder -p <project>")


def test_orchestrator_verifies_deepseek_before_switching():
    text = (PLUGIN / "ORCHESTRATOR.md").read_text()
    assert text.index("eco verify deepseek") < text.index("eco coder -p <project>")


def test_spec_documents_deepseek_as_the_default_coder():
    text = (ROOT / "docs" / "SPEC.md").read_text()
    assert "DeepSeek is the default coder" in text
    assert "eco coder [haiku|ergo|deepseek|off] -p P" in text
    assert "no value → `deepseek` when usable, else `haiku`" in text


def test_gitignore_ignores_worktrees_but_not_the_build_skill():
    if not (ROOT / ".git").exists():
        pytest.skip("not a git checkout")
    def ignored(path):
        return subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", "--no-index", path],
                              capture_output=True).returncode == 0
    assert not ignored("plugin/skills/build/SKILL.md")
    assert ignored(".claude/worktrees/example")
    tracked = subprocess.run(["git", "-C", str(ROOT), "ls-files", "--error-unmatch",
                              "plugin/skills/build/SKILL.md"], capture_output=True)
    assert tracked.returncode == 0


def test_doctrine_routes_to_the_four_modes():
    d = (PLUGIN / "ORCHESTRATOR.md").read_text()
    for n in SKILLS:
        assert f"eco-team:{n}" in d, n
    assert "try" in d.lower() and "only when the operator" in d.lower()
    assert len(d.split()) < 900


ALL_MD = sorted([*(PLUGIN / "agents").glob("*.md"), *(PLUGIN / "skills").glob("*/SKILL.md")])


@pytest.mark.parametrize("path", ALL_MD, ids=lambda p: str(p.relative_to(PLUGIN)))
def test_frontmatter_is_strictly_valid_yaml(path):
    fm = yaml.safe_load(path.read_text().split("---")[1])
    assert isinstance(fm, dict) and all(isinstance(fm[k], str) for k in ("name", "description"))


def test_no_plan_agents_and_no_plan_documents():
    blob = "".join(p.read_text() for p in PLUGIN.rglob("*") if p.is_file())
    assert "plan-writer" not in blob
    d = (PLUGIN / "ORCHESTRATOR.md").read_text().lower()
    assert "no plan document" in d and "slice" in d


def test_test_coder_works_from_the_checklist_and_reverts_to_prove_tests():
    _, text = front("test-coder")
    low = text.lower()
    assert "acceptance checklist" in low and "revert check" in low and "never change application code" in low
    assert "mock only at boundaries" in low or "mocks only at boundaries" in low


@pytest.mark.parametrize("name", ["coder", "engine-coder"])
def test_implementers_write_no_tests(name):
    _, text = front(name)
    assert "write no tests" in text.lower() and "test-coder" in text


def test_build_runs_tests_after_the_code_and_fix_keeps_the_regression_test_with_the_coder():
    assert "acceptance checklist" in skill("build")[1].lower()
    assert "regression test" in skill("fix")[1].lower()
