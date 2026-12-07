# eco-router

Economical coding with Claude Code using DeepSeek, Ergo and Haiku.

Extra Claude Code capacity without losing your setup: one local LiteLLM gateway routes Claude
(subscription login), Ergo-1.0 (Bedrock) and DeepSeek. DeepSeek is the standard coding backend.
See [docs/SPEC.md](docs/SPEC.md).

## Quickstart

```bash
uv tool install git+https://github.com/neeschit/eco-router   # or: uv tool install <path to this folder>
eco up                      # starts the gateway on :4000 and names the env file for missing keys
```

`eco up` works with no keys (Claude/Haiku only) and tells you what is missing. Add the DeepSeek key to
the env file `eco up` names (`~/.config/eco-router/env`), then verify and switch:

```bash
echo 'DEEPSEEK_API_KEY=<key>' >> ~/.config/eco-router/env
eco verify deepseek         # cache-test gate; must pass before the coder switch
eco coder -p <project>      # DeepSeek is the default, same as `eco coder deepseek -p <project>`
eco down                    # stop the gateway
```

### Alternatives

Ergo and Haiku are one-line alternatives: `eco coder ergo -p <project>` or
`eco coder haiku -p <project>` (Haiku needs no key or verification). For Ergo:

```bash
eco keys create             # Bedrock key for Ergo, saved privately; never printed
eco verify ergo             # cache-test gate for Ergo
eco coder ergo -p <project>
```

Develop: `uv sync && uv run pytest` (offline), `-m integration` (real LiteLLM vs stubs), `-m live -s` (real providers, needs keys).
