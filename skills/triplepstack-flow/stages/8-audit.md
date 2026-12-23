# 8 Audit

A fresh reader that did not write the code checks the finished work against the user's real goal.

1. Compare the result with the user's first request, and with the ticket if there is one, not only with the plan. Does it solve the real problem?
2. Before generating the audit prompt, update every `done_when` item in `.flow/brief.json` so `proof` points to the **latest passing** proof run number on the current tree (or a current artifact/recording), avoiding a wasted audit round over stale links.
3. Run the audit in an isolated context (using `references/audit-guide.md` and the recorded proof run summary automatically embedded by `flow`):
   - If `flow settings` configures `audit` tools (or a second provider CLI is installed and allowed), run `flow review <auditor> --mode audit`.
   - Otherwise run `flow prompt audit`, spawn the read-only `triplepstack-auditor` subagent (or a fresh read-only subagent) with only `.flow/audit-prompt.md`, and record its JSON via `flow record-review --reviewer subagent --mode audit`.
4. Handle its findings as in stages 6 and 7 (using `flow mark`), then rerun proof and audit if code changed. Audits are capped by `max_rounds` in `flow settings` (two by default): after the last one, fix and prove what it found, mark each finding, and tell the user those fixes were not audited again. `flow check` accepts that only while the code is exactly what you marked.
5. For a risky change, run the project's security scanner if it has one. If not, say so.

Run `flow check audit`.
