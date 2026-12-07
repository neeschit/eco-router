# eco-team

Turns a Claude Code session into an orchestrator that never writes code and delegates to a nine-agent team
(architect, expert, coder, engine-coder, test-coder, cheaper-branch-reviewer, diff-reviewer, researcher, ops).
Where a team would normally use Sonnet, the agents run on eco models (Ergo-1.0, DeepSeek or Haiku) through the
eco-router gateway, chosen per project with `eco coder` (DeepSeek is the default coder; Ergo and Haiku are
alternatives). Architect and expert stay on Opus and ops on
Haiku. A SessionStart hook injects the orchestrator rules; there are no plan or spec documents.

Setup: install eco-router, run `eco up`, then `eco verify deepseek`, then `eco coder -p <project>`.
Other backends: `eco verify <backend>`, then `eco coder <backend> -p <project>`.
