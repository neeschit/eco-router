# eco-router spec

Extra Claude Code capacity without losing the existing setup. One local LiteLLM gateway routes
**Claude** (subscription login, never API-priced), **Ergo-1.0** (Bedrock) and **DeepSeek**.
Per project and per session you choose which backend runs the **coder** agents and which model runs
the **orchestrator**. Haiku is a third coder option, so all three can be compared.

## Concepts
- **Backends** (coder): `haiku`, `ergo`, `deepseek`; **DeepSeek is the default coder**. **Orchestrator models**:
  `haiku`, `ergo`, `deepseek-flash`, `deepseek-pro`, exposed in `/model` as `claude-eco-<name>`.
- **Tiers**: agents point at `eco-low|eco-medium|eco-high`. The request header `x-litellm-tags: <backend>`
  picks the backend. Ergo tiers set reasoning effort; DeepSeek all tiers = flash; Haiku = all tiers.
- **Fallback**: when the project's coder backend is not usable (never verified, verification expired),
  `eco coder` with no value, `eco run` and the SessionStart hook use `haiku` instead; `eco status` reports
  `effective` and `fallback`. An explicit `eco coder <backend>` is never overridden.
- **eco agents**: `eco-<name>.md`, generated from the originals (only `name`, `description`, `model` differ).
  Originals are never modified. Tier comes from `effort:` (low→low, medium→medium, high/xhigh/max→high, none→medium).
- **State** lives in `<project>/.claude/settings.local.json` (env + SessionStart hook) and `<project>/.claude/eco.json`.
  Nothing outside `<project>/.claude/` is written. No secrets are written anywhere.

## Commands
`eco config [--out F] [--upstream backend=URL ...]` · `eco coder [haiku|ergo|deepseek|off] -p P` (no value → `deepseek` when usable, else `haiku`) ·
`eco orch <haiku|ergo|deepseek-flash|deepseek-pro|off> -p P` · `eco off -p P` · `eco status -p P` ·
`eco agents sync [--check] [--agents a,b] -p P` · `eco hook session-start -p P` ·
`eco install [--shared] -p P` ·
`eco cache-test --base-url U --model M ... [--api anthropic|openai]` · `eco gateway start|stop|status`

## Acceptance criteria
- **AC1 config**: generated gateway config has the Claude passthrough, four `claude-eco-*` picker models, and
  `eco-low|medium|high` for each backend tagged with that backend; tag filtering on; master key set;
  credentials only as `os.environ/...` refs; `--upstream` overrides a backend's api_base.
- **AC2 project switch**: `coder`/`orch` merge into settings preserving every other key; set base URL, gateway key
  header (+ tag header when a coder backend is set), model discovery, `ANTHROPIC_MODEL` for orch; idempotent;
  `off` removes only what eco wrote; refuses (exit 2) to overwrite a pre-existing different `ANTHROPIC_BASE_URL`
  or `ANTHROPIC_CUSTOM_HEADERS`.
- **AC3 agents**: sync creates eco copies as above, idempotent, originals byte-identical, `--check` exits 1 when stale,
  missing sources skipped with a warning.
- **AC4 hook**: `coder`/`orch` install a SessionStart hook; it prints context naming the backend and the
  `coder → eco-coder` dispatch map; prints nothing when off; `off` removes the hook.
- **AC5 cache-test**: sends N identical long-prefix requests, reads cache fields for Anthropic, OpenAI and DeepSeek
  usage shapes, reports per-call tokens, hit rate over calls 2..N and optional cost; exit 0 when hit rate ≥ threshold, else 1.
- **AC6 routing (integration)**: with stub upstreams, `eco-low` + tag `ergo`/`deepseek`/`haiku` reaches the matching
  stub; `/v1/models` lists the `claude-eco-*` models; requests without the gateway key are rejected.
- **AC7 gateway lifecycle (integration)**: `start` is idempotent and `status`/`stop` reflect reality, on a chosen port.
- **AC8 default coder**: `eco coder -p P` with no value sets `deepseek` when it is usable; when deepseek has a
  verification problem (never verified, verification expired) it sets `haiku` instead, prints why and how to
  switch back, and exits 0. An explicit `eco coder deepseek` still refuses with exit 2 (unverified → hinting
  `eco verify deepseek`); `--force` skips the gate.
- **AC9 live (skipped without keys)**: each backend, through the gateway, passes `cache-test` at ≥ 0.8.
- **AC10 install**: `eco install` adds the `eco-router` marketplace only when `claude plugin marketplace list`
  does not show it, then installs `eco-team@eco-router`, prints each action, is idempotent, and exits non-zero
  with a clear message when the `claude` CLI is not on PATH. `eco install --project P --shared` makes no CLI
  calls and merges `extraKnownMarketplaces["eco-router"]` and `enabledPlugins["eco-team@eco-router"]` into
  `P/.claude/settings.json` without overwriting other keys, idempotently; it refuses (exit 2) when the file is
  not valid JSON.

## Out of scope for this climb
`eco bakeoff`, the `/eco` slash command, applying anything to learning-is-fun, installing a launchd service.
