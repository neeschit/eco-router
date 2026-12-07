import yaml

BACKENDS = ["haiku", "ergo", "deepseek"]


def cfg(eco, *extra):
    rc, out, err = eco("config", *extra)
    assert rc == 0, err
    return yaml.safe_load(out)


def test_has_claude_passthrough_and_picker_models(eco):
    names = [m["model_name"] for m in cfg(eco)["model_list"]]
    assert "anthropic/*" in names
    for m in ["haiku", "ergo", "deepseek-flash", "deepseek-pro"]:
        assert f"claude-eco-{m}" in names


def test_every_backend_has_all_three_tiers_tagged(eco):
    entries = cfg(eco)["model_list"]
    for backend in BACKENDS:
        for tier in ["low", "medium", "high"]:
            hit = [e for e in entries if e["model_name"] == f"eco-{tier}" and e["litellm_params"].get("tags") == [backend]]
            assert len(hit) == 1, (backend, tier)


def test_tag_filtering_and_master_key(eco):
    c = cfg(eco)
    assert c["router_settings"]["enable_tag_filtering"] is True
    assert c["general_settings"]["master_key"] == "sk-eco-local"


def test_ergo_tiers_set_reasoning_effort(eco):
    entries = cfg(eco)["model_list"]
    eff = {e["model_name"]: e["litellm_params"]["extra_body"]["reasoning"]["effort"]
           for e in entries if e["litellm_params"].get("tags") == ["ergo"]}
    assert eff == {"eco-low": "low", "eco-medium": "medium", "eco-high": "high"}


def test_deepseek_high_is_pro_others_flash(eco):
    m = {e["model_name"]: e["litellm_params"]["model"]
         for e in cfg(eco)["model_list"] if e["litellm_params"].get("tags") == ["deepseek"]}
    assert m == {"eco-low": "deepseek/deepseek-flash", "eco-medium": "deepseek/deepseek-flash",
                 "eco-high": "deepseek/deepseek-v4-pro"}


def test_credentials_are_env_refs_never_literals(eco):
    rc, out, _ = eco("config")
    keys = [l.split(":", 1)[1].strip() for l in out.splitlines() if l.strip().startswith("api_key:")]
    assert keys and all(k.startswith("os.environ/") for k in keys)


def test_upstream_override_sets_api_base(eco):
    entries = cfg(eco, "--upstream", "ergo=http://127.0.0.1:9999/v1")["model_list"]
    ergo = [e for e in entries if e["litellm_params"].get("tags") == ["ergo"]]
    assert ergo and all(e["litellm_params"]["api_base"] == "http://127.0.0.1:9999/v1" for e in ergo)


def test_out_writes_file(eco, tmp_path):
    f = tmp_path / "l.yaml"
    assert eco("config", "--out", f)[0] == 0
    assert "model_list" in yaml.safe_load(f.read_text())


def ergo_bases(c):
    return {e["litellm_params"]["api_base"] for e in c["model_list"] if e["litellm_params"].get("tags") != ["haiku"]
            and "ergo" in e["litellm_params"]["model"]}


def test_ergo_defaults_to_us_east_1(eco):
    assert ergo_bases(cfg(eco)) == {"https://bedrock-runtime.us-east-1.amazonaws.com/openai/v1"}


def test_region_flag_and_env(eco, monkeypatch):
    assert ergo_bases(cfg(eco, "--region", "eu-west-1")) == {"https://bedrock-runtime.eu-west-1.amazonaws.com/openai/v1"}
    monkeypatch.setenv("ECO_BEDROCK_REGION", "us-east-2")
    assert ergo_bases(cfg(eco)) == {"https://bedrock-runtime.us-east-2.amazonaws.com/openai/v1"}
