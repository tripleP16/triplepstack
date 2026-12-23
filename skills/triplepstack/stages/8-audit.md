# 8 Audit

A provider that neither wrote nor reviewed the code checks the finished work.

1. Compare the result with the user's first request, and with the ticket if there is one, not only with the plan. Does it solve the real problem?
2. For each `done_when` item in the brief, set `proof` to the proof number, file or recording that shows it.
3. Run `flow review <auditor> --mode audit`, with the auditor from `flow settings` or the table in stage 6. If that provider is missing, use one that did not write the code, and tell the user.
4. Handle its findings as in stages 6 and 7, then rerun the proof and the audit. Two audits are the limit.
5. For a risky change, run the project's security scanner if it has one. If not, say so.

Run `flow check audit`.
