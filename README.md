# eco-router

Economical coding with Claude Code using DeepSeek, Ergo and Haiku.

Extra Claude Code capacity without losing your setup: one local LiteLLM gateway routes Claude
(subscription login), Ergo-1.0 (Bedrock) and DeepSeek. See [docs/SPEC.md](docs/SPEC.md).

## Quickstart

```bash
uv tool install git+https://github.com/neeschit/eco-router   # or: uv tool install <path to this folder>
eco up                      # starts the gateway on :4000 and says which backends have keys
```

`eco up` works with no keys (Claude/Haiku only) and tells you what is missing. Then:

```bash
eco keys create             # Bedrock key for Ergo, saved privately; never printed
eco coder ergo -p <project> # after `eco cache-test --record ergo` passes; see docs/SPEC.md
eco down                    # stop the gateway
```

Develop: `uv sync && uv run pytest` (offline), `-m integration` (real LiteLLM vs stubs), `-m live -s` (real providers, needs keys).
