# 6 Review

Two fresh readers find more than one, and different providers miss different things. Reviewers only report. They work in a throwaway copy of the code.

Use the reviewers named in `flow settings`. If it names none:

| You are running in | Review with | Keep for the audit |
|---|---|---|
| Claude | `claude` and `codex` | `gemini` |
| Codex | `codex` and `gemini` | `claude` |
| Gemini | `gemini` and `codex` | `claude` |

1. Run `flow review <name>` for each. The advice for this stack goes along by itself. This sends the change to that provider. If the project's rules forbid that, ask first.
2. If one is missing or fails, say so and use another. A failed review is not a clean review.
3. Check every finding in `.flow/findings.json` yourself, against the code, its callers and its tests. Merge duplicates by rejecting the copy and naming the one you keep.
4. If a finding is wrong, set `rejected` and write the proof in `note`. If you only disagree with its severity, ask the user. Do not lower it yourself.

Tell the user the count per severity, and quote the blockers. If the run has no fix stage, stop here with the list, worst first, and change nothing.
