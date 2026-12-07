---
name: fix
description: "Use when something is broken, wrong or got worse: a defect report, a failing test, a regression. Find the root cause before fixing."
---

# Fix

First, tell the operator: "Using the `eco-team:fix` skill to find the cause before we fix it."

1. Read the evidence inline (the report, the log, the failing test) and reproduce it. Name the root cause, with the
   evidence, before any dispatch. Still unclear after two tries: `researcher`, then `expert`.
2. The brief is the dispatch, with no plan: the symptom, the root cause, the change wanted, and the test that fails
   now and must pass after.
3. Dispatch `coder` (`engine-coder` for core logic) in the fix's own worktree. It writes the regression test, which fails
   now and passes after (no test coder here).
4. Read the diff and run the gates inline. A non-trivial diff gets `diff-reviewer`. `ops` opens the PR.
5. If the fix turns out to need design, stop and switch to `eco-team:build`.
