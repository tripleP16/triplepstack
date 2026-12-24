# 8 Audit

A fresh reader that did not write the code checks the finished work against the user's real goal.

1. Compare the result with the user's first request, and with the ticket if there is one, not only with the plan. Does it solve the real problem?
2. Before generating the audit prompt, update every `done_when` item in `.flow/brief.json` so `proof` points to the **latest passing** proof run number on the current tree (or a current artifact/recording), avoiding a wasted audit round over stale links.
3. If stage 6 ran one combined pass (`flow prompt both`) on the current code and the change has no risk, the audit is done: run `flow check audit` and go on. Otherwise run the audit in an isolated context (using `references/audit-guide.md` and the recorded proof run summary automatically embedded by `flow`):
   - If `flow settings` names `audit` tools, run `flow review <auditor> --mode audit`. Another installed CLI sends the diff to that provider: ask the user once before using it.
   - Otherwise run `flow prompt audit`, spawn the read-only `triplepstack:triplepstack-auditor` subagent (`triplepstack-auditor` when installed with `flow install-agents`, or a fresh read-only subagent) with only `.flow/audit-prompt.md`, and record its JSON via `flow record-review --reviewer subagent --mode audit`.
   - A `done_when` proof is `proof <n>` (a passing run of a real check on the current code, not `ls`, `cat` or `echo`) or the path of a recording or screenshot this change made, new or changed since the base, saved under `.flow/` (such as `.flow/visual-after.png`: git ignores it, so it is never committed, and the host flavor says how to attach it to the PR) (`.png`, `.jpg`, `.gif`, `.webp`, `.mp4`, `.webm`, `.mov`, a trace `.zip`, `.har` or `.pdf`). Free text, notes, images already on the base branch, empty or renamed files (the file must start with its format's bytes) and files older than `flow start` do not count; nor does a run that prints, lists or runs code written inline, or an e2e run that is not the locked e2e command and shows no tests.
4. Handle its findings as in stages 6 and 7 (using `flow mark`), then rerun proof and audit if code changed. Audits are capped by `max_rounds` in `flow settings` (two by default): after the last one, fix and prove what it found, mark each finding, and tell the user those fixes were not audited again. `flow check` accepts that only while the code is exactly what you marked.
5. For a risky change, run the project's security scanner through `flow run --kind security -- <command>` if it has one (`flow start` names the ones it finds). If not, say so.

Run `flow check audit`.
