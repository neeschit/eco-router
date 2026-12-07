# eco-router

Economical coding with Claude Code using DeepSeek, Ergo and Haiku.

Extra Claude Code capacity without losing your setup: one local LiteLLM gateway routes Claude
(subscription login), Ergo-1.0 (Bedrock) and DeepSeek. See [docs/SPEC.md](docs/SPEC.md).

```bash
uv sync
uv run pytest                      # unit + acceptance (fast, offline)
uv run pytest -m integration       # real LiteLLM gateway in front of stub upstreams
uv run pytest -m live -s           # real providers; needs keys, skipped otherwise
```

Keys never live in the repo: put `AWS_BEARER_TOKEN_BEDROCK` and `DEEPSEEK_API_KEY` in
`~/.config/eco-router/env` (`chmod 600`). `eco coder|orch <backend|off> -p <project>` switches a project;
`eco agents sync -p <project>` generates the `eco-*` agents; `eco cache-test` measures prompt caching.
