# 7 Fix

1. Fix every **blocker, hard, medium** and **soft** finding. This and the numbers below are the defaults: `flow settings` wins.
2. Fix at least 60% of the **could** findings, starting with those that help users or the next developer most. Mark the rest `skipped` with a reason. If fewer than 60% make sense, ask the user instead of adding weak changes.
3. Fix the cause, in the smallest way. A fix that grows into new work goes back to the user.
4. For each one set `status` to `fixed` and write in `note` how you proved it.
5. Run stage 5 again if it is part of this run.
6. If you fixed a blocker or hard finding, run one more review with the provider that found it.

Two review rounds are the limit, because repeated AI edits start adding new problems. If serious findings remain after the second, stop and show the user.

Run `flow check fix`.
