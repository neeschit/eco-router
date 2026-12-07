---
name: build
description: "Use for work headed to main that has something to design: a new capability or a multi-step change. Request, steps, code, tests, review, PR."
---

# Build

First, tell the operator: "Using the `eco-team:build` skill to take this from request to PR."

1. Settle what, why and what is out of scope with the operator. Write no spec or plan document. State the
   acceptance checklist: one line per observable outcome, main path first.
2. Slice the work yourself into small ordered steps, each one commit that leaves the tree green.
3. One dispatch per step: `engine-coder` for core logic and shared interfaces, `coder` for the rest. They write no
   tests. Read each report and run the project's gates inline.
4. After the last step, `test-coder` writes the tests from the checklist (skip for a docs-only batch).
5. `cheaper-branch-reviewer` reviews and cleans the branch, then `architect` checks it solves the request.
6. `ops` commits and opens the PR. Never merge.

A coder that fails twice: send `expert`, never a first dispatch.
