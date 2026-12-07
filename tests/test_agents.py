import re

import yaml

AGENTS = "coder,engine-coder,plan-writer,diff-reviewer"


def fm(path):
    return dict(re.findall(r"^(\w+): (.*)$", path.read_text().split("---")[1], re.M))


def sync(eco, project, *extra):
    return eco("agents", "sync", "--agents", AGENTS, *extra, "-p", project)


def test_creates_eco_copies_with_tier_models(project, eco):
    assert sync(eco, project)[0] == 0
    d = project / ".claude" / "agents"
    want = {"coder": "eco-low", "engine-coder": "eco-medium", "plan-writer": "eco-high", "diff-reviewer": "eco-medium"}
    for name, model in want.items():
        f = fm(d / f"eco-{name}.md")
        assert f["name"] == f"eco-{name}" and f["model"] == model


def test_only_name_description_model_differ(project, eco):
    sync(eco, project)
    d = project / ".claude" / "agents"
    a, b = (d / "coder.md").read_text().splitlines(), (d / "eco-coder.md").read_text().splitlines()
    assert len(a) == len(b)
    assert {i for i, (x, y) in enumerate(zip(a, b)) if x != y} == {1, 2, 3}
    assert yaml.safe_load("\n".join(b[1:4]))["description"].startswith("[eco] ")


def test_originals_untouched(project, eco):
    d = project / ".claude" / "agents"
    before = {p.name: p.read_bytes() for p in d.glob("*.md")}
    sync(eco, project)
    assert (d / "eco-coder.md").exists()
    assert all((d / n).read_bytes() == b for n, b in before.items())


def test_idempotent_and_check(project, eco):
    assert sync(eco, project, "--check")[0] == 1     # nothing generated yet -> stale
    sync(eco, project)
    d = project / ".claude" / "agents"
    first = {p.name: p.read_bytes() for p in d.glob("eco-*.md")}
    sync(eco, project)
    assert {p.name: p.read_bytes() for p in d.glob("eco-*.md")} == first
    assert sync(eco, project, "--check")[0] == 0
    (d / "coder.md").write_text((d / "coder.md").read_text().replace("effort: low", "effort: high"))
    assert sync(eco, project, "--check")[0] == 1     # original changed -> stale


def test_missing_source_warns_and_continues(project, eco):
    rc, _, err = eco("agents", "sync", "--agents", "coder,nope", "-p", project)
    assert rc == 0 and "nope" in err
    assert (project / ".claude" / "agents" / "eco-coder.md").exists()


def test_default_list_skips_non_coder_agents(project, eco):
    eco("agents", "sync", "-p", project)
    assert not (project / ".claude" / "agents" / "eco-architect.md").exists()
    assert (project / ".claude" / "agents" / "eco-coder.md").exists()


def strict(path):
    return yaml.safe_load(path.read_text().split("---")[1])


def test_generated_frontmatter_is_valid_yaml_even_for_awkward_descriptions(project, eco):
    d = project / ".claude" / "agents"
    # plain value with ": " (invalid strict YAML, but what real agent files contain), and a quoted one
    (d / "coder.md").write_text((d / "coder.md").read_text().replace(
        "description: Sonnet, low effort. Implementation.", "description: Sonnet, low effort. Peer: reviews things."))
    (d / "engine-coder.md").write_text((d / "engine-coder.md").read_text().replace(
        "description: Sonnet, medium effort. Engine code.", 'description: "Quoted: engine \\"code\\"."'))
    sync(eco, project)
    assert strict(d / "eco-coder.md")["description"].startswith("[eco] Sonnet, low effort.")
    assert "Peer: reviews things." in strict(d / "eco-coder.md")["description"]
    assert strict(d / "eco-engine-coder.md")["description"] == '[eco] Quoted: engine "code".'
    assert strict(d / "eco-plan-writer.md")["model"] == "eco-high"
