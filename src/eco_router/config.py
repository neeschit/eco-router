"""Gateway (LiteLLM) config generation."""
import os

import yaml

MASTER_KEY = "sk-eco-local"
GATEWAY_URL = "http://127.0.0.1:4000"
BACKENDS = ("haiku", "ergo", "deepseek")
ORCH_MODELS = ("haiku", "ergo", "deepseek-flash", "deepseek-pro")
TIERS = ("low", "medium", "high")
DEFAULT_REGION = "us-east-1"


def _params(backend: str, model: str, effort: str | None, upstream: dict, region: str) -> dict:
    if backend == "haiku":
        p = {"model": "anthropic/claude-haiku-latest"}          # subscription login is forwarded
    elif backend == "ergo":
        p = {"model": "openai/global.amazon.ergo-1.0", "api_base": f"https://bedrock-runtime.{region}.amazonaws.com/openai/v1",
             "api_key": "os.environ/AWS_BEARER_TOKEN_BEDROCK",
             "extra_body": {"reasoning": {"effort": effort or "medium"}}}
    else:
        p = {"model": f"deepseek/{model}", "api_key": "os.environ/DEEPSEEK_API_KEY"}
    if backend in upstream:
        p["api_base"] = upstream[backend]
    return p


def build(upstream: dict[str, str] | None = None, region: str | None = None) -> dict:
    up = upstream or {}
    region = region or os.environ.get("ECO_BEDROCK_REGION") or DEFAULT_REGION
    # Untagged deployments would be filtered out of any request carrying a tag header,
    # so non-tier deployments accept every backend tag.
    every = list(BACKENDS)
    models: list[dict] = [{"model_name": "anthropic/*", "litellm_params": {"model": "anthropic/*", "tags": every}}]
    picker = {"haiku": ("haiku", "claude-haiku-latest", None), "ergo": ("ergo", "ergo", "medium"),
              "deepseek-flash": ("deepseek", "deepseek-flash", None),
              "deepseek-pro": ("deepseek", "deepseek-v4-pro", None)}
    for name, (backend, model, effort) in picker.items():
        models.append({"model_name": f"claude-eco-{name}",
                       "litellm_params": {**_params(backend, model, effort, up, region), "tags": every}})
    for backend in BACKENDS:
        for tier in TIERS:
            model = "deepseek-v4-pro" if tier == "high" else "deepseek-flash"
            models.append({"model_name": f"eco-{tier}",
                           "litellm_params": {**_params(backend, model, tier, up, region), "tags": [backend]}})
    return {"model_list": models,
            "litellm_settings": {"drop_params": True},
            "router_settings": {"enable_tag_filtering": True},
            "general_settings": {"master_key": MASTER_KEY}}


def render(upstream: dict[str, str] | None = None, region: str | None = None) -> str:
    return yaml.safe_dump(build(upstream, region), sort_keys=False)
