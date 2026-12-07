# eco-team

Turns a Claude Code session into an orchestrator that never writes code and delegates to a nine-agent team
(architect, expert, coder, engine-coder, test-coder, cheaper-branch-reviewer, diff-reviewer, researcher, ops).
Where a team would normally use Sonnet, the agents run on eco models (Ergo-1.0, DeepSeek or Haiku) through the
eco-router gateway, chosen per project with `eco coder` (DeepSeek is the default coder; Ergo and Haiku are
alternatives). Architect and expert stay on Opus and ops on
Haiku. A SessionStart hook injects the orchestrator rules; there are no plan or spec documents.

Install: `uv tool install git+https://github.com/neeschit/eco-router`, then `eco install`, or:

```bash
claude plugin marketplace add neeschit/eco-router
claude plugin install eco-team@eco-router
```

Setup: run `eco up`, then `eco verify deepseek`, then `eco coder -p <project>`.
Other backends: `eco verify <backend>`, then `eco coder <backend> -p <project>`.
