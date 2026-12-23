# How to review

Check two things apart: is it **the right thing** (matches the goal, nothing missing, nothing extra), and is it **built well** (correct, secure, fast enough, simple, tested, in the style of the code around it).

| Severity | Meaning |
|---|---|
| blocker | Data loss, security hole, crash, or the goal is not met |
| hard | Wrong result in a real case, or a broken contract |
| medium | Breaks in an unlikely case, a missing test for important logic, or a clear slowdown |
| soft | Works, but is hard to understand or change |
| could | A real improvement that nobody would miss |

- Report only what you can prove. In `evidence`, give the input or the path through the code that makes it fail.
- Before reporting, look for a caller, guard or test that rules it out.
- Mark a problem that existed before this change with "existing:" in the claim.
- No praise, summaries, or filler. Skip what a linter or formatter already reports. No findings is a valid answer.
- Look hard at the tests: would they fail if the new code were wrong?
- Flag comments that repeat the code, dead code, copies of an existing helper, and options nobody asked for.
- Stay inside the goal: never ask for new public APIs or out-of-scope features, and mark optional refactors `could` rather than `soft`.
