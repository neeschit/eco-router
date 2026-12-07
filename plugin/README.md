# eco-team

Turns a Claude Code session into an orchestrator that never writes code and delegates to a ten-agent team
(plan-writer, architect, coder, engine-coder, cheaper-branch-reviewer, diff-reviewer, researcher, expert, ops).
Where a team would normally use Sonnet, the agents run on eco models (Ergo-1.0, DeepSeek or Haiku) through the
eco-router gateway, chosen per project with `eco coder <backend>`. Architect and expert stay on Opus and ops on
Haiku. A SessionStart hook injects the orchestrator rules; no skills or spec documents are used.

Setup: install eco-router, run `eco gateway start`, then `eco coder <backend> -p <project>`.
