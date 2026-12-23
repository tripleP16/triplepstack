# 8 Audit

A fresh reader that did not write the code checks the finished work against the user's real goal.

1. Compare the result with the user's first request, and with the ticket if there is one, not only with the plan. Does it solve the real problem?
2. For each `done_when` item in the brief, set `proof` to the proof number, file or recording that shows it.
3. Run the audit in an isolated context:
   - If `flow settings` configures `audit` tools (or a second provider CLI is installed and allowed), run `flow review <auditor> --mode audit`.
   - Otherwise spawn a fresh read-only subagent with only the goal/criteria, `references/review-guide.md`, and the final diff, and record its JSON via `flow record-review --reviewer subagent --mode audit`.
4. Handle its findings as in stages 6 and 7 (using `flow mark`), then rerun proof and audit if code changed. Two audits are the limit: after the second, fix and prove what it found, mark each finding, and tell the user those fixes were not audited again. `flow check` accepts that only while the code is exactly what you marked.
5. For a risky change, run the project's security scanner if it has one. If not, say so.

Run `flow check audit`.
