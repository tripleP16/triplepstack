# 6 Review

Fresh context beats self-review. Reviewers only report and never edit the repository.

**Default (works with a single provider):** run `flow prompt review`. It writes `.flow/review-prompt.md`, the same prompt `flow review` sends: the review guide, the stack advice, the goal and criteria, any previously rejected findings for verification, the reply schema, and the diff from the base (with lockfiles/generated noise summarized as stats). Spawn the read-only `triplepstack-reviewer` subagent (or a fresh read-only subagent) with only that file, save its JSON reply, and record it:

`flow record-review --reviewer subagent --mode review --file <json>` (or via stdin).

The script cannot see whether a review handed in this way really ran, so `flow check pr` lists them. Tell the user which reviews you recorded yourself.

**Optional cross-provider review:** if `flow settings` names `review` tools—or another CLI (`claude`, `codex`) is installed and the project allows sending diffs to it—run `flow review <name>` for each. It exports an isolated snapshot (no `.git` link, no `.env`/secret files, no repo agent instruction files) and records the findings automatically. Ask first if project rules restrict external providers.

1. If a reviewer is missing or fails, say so and fall back to a fresh subagent session. A failed review is not a clean review.
2. Check every finding in `.flow/findings.json` yourself, against the code, its callers and its tests. Merge duplicates by marking the copy `rejected` with `flow mark`.
3. If a finding is wrong, mark it with `flow mark <ID> rejected --note "<file:line proof>"`. If you only disagree with its severity, ask the user. Do not lower it yourself.

Tell the user the count per severity, and quote the blockers. If the run has no fix stage, stop here with the list, worst first, and change nothing.
