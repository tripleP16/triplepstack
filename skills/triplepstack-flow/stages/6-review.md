# 6 Review

Fresh context beats self-review. Reviewers only report and never edit the repository.

**Default (works with a single provider):** run `flow prompt review`. It writes `.flow/review-prompt.md`, the same prompt `flow review` sends: the review guide, the stack advice, the goal and criteria, any previously rejected findings for verification, the reply schema with a one-time `review_id`, and the diff from the base (secrets redacted, lockfiles summarized as stats). Spawn the read-only `triplepstack:triplepstack-reviewer` subagent (`triplepstack-reviewer` when installed with `flow install-agents`, or any fresh read-only subagent) with only that file, save its JSON reply, and record it:

`flow record-review --reviewer subagent --mode review --file <json>` (or via stdin).

A reply counts only with the `review_id` of the latest prompt, on the code that prompt was made from, once. The script still cannot see whether the review really ran, so `flow check pr` lists recorded reviews. Tell the user which ones you recorded yourself.

**No risk (most full flows):** use `flow prompt both` instead of `flow prompt review`: give a fresh read-only reviewer (the `triplepstack-reviewer` subagent) only `.flow/both-prompt.md`, and record its reply with `flow record-review --reviewer subagent --mode both --file <reply>`, or run `flow review <cli> --mode both`. One fresh reader reviews and audits in one pass, which saves a whole round of tokens and time; `flow start` says when it applies. Stage 8 then only checks that `done_when` points to current proof, unless code changed after the pass. Keep them apart when the user asks, when `audit` tools are named in `flow settings`, or for a risky change: there a combined pass does not count as the audit.

**Risky change:** `verified_review` in `flow settings` (default `risky`) asks for one review that flow runs itself: `flow review <claude|codex|agy>`. It exports an isolated snapshot (no `.git` link, no `.env`/secret files, no agent instruction or config files), sends it to the reviewer CLI in read-only mode with only that CLI's own sign-in variables, and records the findings and which binary ran. A review counts as flow-run only when that binary is the CLI `flow start` found on PATH, and is not in a temporary folder, the project, or a small script: if the user installed one somewhere unusual, they list its full path in `trusted_reviewers`. The audit of a risky change needs the same (`flow review <cli> --mode audit`). That review must be of the code as it is when the gates run: after further edits, run it again (only the fixes of a final round whose limit was reached are excused). This sends the diff to that provider: use a reviewer named in `review` in `flow settings`, or ask the user once before the first one. When the settings name several, `flow review all` runs them at the same time, each on its own snapshot, and lists a problem two of them found once, with the worse severity. If none is installed, say so and ask the user.

1. If a reviewer is missing or fails, say so and fall back to a fresh subagent session. A failed review is not a clean review.
2. Check every finding in `.flow/findings.json` yourself, against the code, its callers and its tests. Merge duplicates by marking the copy `rejected` with `flow mark`.
3. If a finding is wrong, mark it with `flow mark <ID> rejected --note "<file:line proof>"`. A rejected blocker or hard finding must cite a real `file:line`, and `flow check pr` shows it to the user. If you only disagree with its severity, ask the user. Do not lower it yourself.

Tell the user the count per severity, and quote the blockers. If the run has no fix stage, stop here with the list, worst first, and change nothing.
