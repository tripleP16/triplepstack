# 7 Fix

1. Fix every **blocker, hard, medium** and **soft** finding (or whatever `must_fix` lists in `flow settings`).
2. **Could** findings are optional by default (`could_share: 0.0` in `flow settings`). Fix only those that clearly help without adding scope creep or churn; mark the rest `skipped` with a brief reason. If the project sets a higher `could_share`, meet it or ask the user instead of making weak edits.
3. Fix the cause, in the smallest way. A fix that grows into new work goes back to the user.
4. Record every decision through the CLI:
   `flow mark <ID> <fixed|rejected|skipped> --note "<how it was proven>"`
   Mark a finding fixed after the change is made and proven, not before: the script refuses while the cited file is unchanged since the report. If the fix lives in another file, name it with `--where <path>`. A rejected blocker or hard finding needs a `file:line` in the note.
5. Run stage 5 again if it is part of this run.
6. If you fixed a `blocker` or `hard` finding, run one more review round on the changed code (a fresh subagent with a new `flow prompt review`, or the external provider that found it via `flow review <name>`).

Review rounds are capped by `max_rounds` in `flow settings` (two by default), because repeated AI edits start adding new problems. If serious findings remain after the last round, stop and show the user.

Run `flow check fix`.
