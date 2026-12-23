# How to audit

Audit checks whether the finished change actually solves the user's goal, satisfies every acceptance criterion, and is backed by real proof. Do not repeat stylistic code review nitpicks unless they create a real defect or gap.

| Severity | Meaning |
|---|---|
| blocker | Goal or acceptance criterion is unmet, unproven, or a security/data-loss hole remains |
| hard | Edge case, threat, or contract in the brief/ticket is broken or missing a real check |
| medium | Proof is weak or mismatched (e.g. a `done_when` proof link points to a failing, stale, or unrelated run), or scope creep introduced risk |
| soft | Unclear mismatch between the change and the brief that should be clarified before PR |
| could | Minor polish that nobody would miss |

- Check every `done_when` item and ticket criterion against both the diff and the recorded proof runs.
- Flag any `done_when` claim whose linked proof failed, ran on older code, or did not exercise the claimed behavior.
- For risky changes, check that every listed threat is mitigated in the code and verified by an attack/negative test.
- Flag scope creep: unrelated edits outside the goal or `out_of_scope` violations.
- No praise, summaries, or filler. Report only what you can prove from the diff, brief, and proof summary. No findings is a valid answer.
