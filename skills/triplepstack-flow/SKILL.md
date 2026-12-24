---
name: triplepstack-flow
description: Script-verified delivery flow from a request or a Jira, Linear, GitHub, GitLab or Azure Boards ticket to a proven, reviewed draft PR or merge request. Use when implementing a ticket, shipping a code change to a PR, fixing a bug test-first, fixing an incident or security advisory in code, planning a change before any code is written (how it would work, with its risks), fixing review comments or failing CI on an open PR, or getting an independent review of a branch before merge that changes nothing. Not for writing only a PR description or commit message, explaining code, bumping dependencies, new-product discovery (triplepstack-greenfield) or auditing a legacy codebase before a rewrite (triplepstack-migration).
license: MIT
compatibility: Requires git and Python 3.9+ (optional gh, glab, az, acli, claude, codex, agy, or tracker MCP).
metadata:
  version: "0.3.0"
---

# triplepstack-flow

Run the whole flow, one stage, or any mix the user asks for.

Open a stage file only when you reach it, because everything you open stays in the conversation. Default to a single session—multi-agent runs multiply token cost. Use subagents only where isolation pays off: fresh read-only verifiers (`triplepstack-reviewer` / `triplepstack-auditor`) for **Review** and **Audit**, `triplepstack-explorer` for broad multi-file **Explore** searches, and worktree-isolated `triplepstack-worker` agents for disjoint `parallel` **Implement** tasks.

`flow` below means `python3 <this folder>/scripts/flow.py`, run inside the project.

## Start

If you are resuming work in a repository that may already have `.flow/brief.json` (for example after a break or context compaction), run `flow status` first to see the current stage, completed gates, open findings, and the next stage file—do **not** run `flow start` again.

For a new piece of work, run `flow start` exactly once: it moves everything already in `.flow/` to `.flow/old/`, so anything written before it is set aside.

1. If the request holds a Jira, Linear, GitHub, GitLab or Azure Boards (`AB#123`) ticket, as a key or a link, run `flow ticket '<key or link>'` and do the **Read** part of `stages/0-ticket.md`.
2. Run `flow detect`, then `flow stack`. It prints the version-filtered advice for this project. Follow it in every stage, and prefer the project's native AST linters (`ruff`, `eslint`, `tsc`, `go vet`, `dart analyze`) as the primary static check. If no stack flavor matches, tell the user in one line and use the project's own commands.
3. Choose what to run from the user's words, and from the ticket if there is one:

| The user says | Run |
|---|---|
| nothing about steps, or only a ticket: small change | `--mode small`: implement, proof, pr |
| nothing about steps, or only a ticket: anything else | `--mode full`: all nine |
| debug, or "why does this fail" | `--mode debug --kind bug`: explore, implement, proof |
| plan, or explore | `--mode plan`: explore, refine, plan |
| review | `--mode review`: only reports, changes nothing |
| review comments or failing CI on an open PR | the branch's flow if it is still there, else `--mode small`; then `flow pr-feedback` (`stages/9-pr.md`, step 2) |
| other steps, "skip audit", "from proof on" | `--stages proof,review,pr`, with exactly the ones they want |
| an incident, a broken release, or a security advisory (CVE, GHSA) | open `references/post-merge.md` first, then `--mode full --kind bug --risk security` for an advisory |

   **Small** means one clear result, at most `small_lines` changed lines outside tests (50 by default, in `flow settings`), and no **risk:** login, permissions, sessions, cryptography, user input, personal data, payments, files, concurrency, data migrations, new dependencies.

4. Run `flow start --goal "<one sentence>" --kind <feature|bug|refactor> --mode <mode> --check <lint|types|test|build|security>`, repeating `--check` for each real check kind the project has. flow finds the usual command from the project's files; name it yourself with `--check test='<command>'` when it cannot. A command in `.triplepstack/settings.json` `commands` wins: a different `--check` for that kind is refused, and so is a test command written inline (`python -c`, `node -e`). A project with tests needs `--check test`; only with the user's yes pass `--no-tests '<their reason>'` instead, and quote that reason in the PR. These commands are locked: only they count as proof. Add `--ticket <key or link>` if there is one, and `--risk` for each risk above. It lists the stage files to follow, in order. If a flow is still running on the branch, `flow start` refuses; `--restart` sets the old one aside, and `flow check` tells the user how many times it was restarted.
5. With a ticket, do the **Record** part of `stages/0-ticket.md`.
6. Tell the user in one line what will run and why.

If the user skips a stage, do as they say. If that leaves a risky change without a review, mention it once.

## Gates

`flow check <refine|plan|proof|fix|audit|pr>` ends the stage of that name, for the stages chosen in this run. A gate is passed when it prints READY. Otherwise fix the cause it names and run it again.

Record proof only through `flow run`, `flow repro` and `flow mutate`, and update review findings only through `flow mark <ID> <fixed|rejected|skipped> --note "<proof>"`. `.flow/proof.json`, `.flow/findings.json` and `.flow/baseline.json` are written by the script alone and signed with a key kept inside `.git`; a file changed by hand stops every gate until `flow start --restart`. Never downgrade `kind`, `checks`, `risk`, `size`, `stages` or `tickets` in `brief.json` after `flow start`, and do not weaken `.triplepstack/settings.json` during a flow: the gates compare both with their state at the start, and the plan with its state when `flow check plan` passed.

Each `flow prompt` carries a one-time `review_id`; `flow record-review` accepts only the reply with the latest id, on the code that prompt was made from.

These files stop honest mistakes, not a determined forger. Before the PR, commit and run `flow verify`: it reruns every locked check on the commit and trusts no file flow wrote, `flow check pr` needs its pass on that commit, and its result goes in the PR so a reviewer or CI can rerun it.

Other commands, each explained in the stage that uses it: `flow worktree create|merge|clean` (parallel tasks, stage 4), `flow perf` (performance targets, stage 5), `flow review all` (several reviewer CLIs at once, stage 6) and `flow compound` (lessons worth keeping for the next change, stage 9). `flow status` and `flow summary` show where a flow stands and what its reviews cost.

If installed via `npx skills add` rather than a native plugin, the subagents and `PreToolUse` guard are not registered. Run `flow install-agents --dry-run` and `flow install-hooks --dry-run`, show the user what they would change, and run them without `--dry-run` only after the user says yes.

## Anti-rationalization

| Temptation | Required action |
|---|---|
| "This change is too small to run tests or check callers." | Run the real check command through `flow run`. Never substitute a no-op command. |
| "I already read the bug, no need for a failing repro." | Write the failing test before the fix, and prove it with `flow repro` once the fix is in. |
| "The reviewer finding is probably a false positive." | Read the exact file, callers, and tests before rejecting with concrete `file:line` proof. |
| "I'll just loosen or skip this flaky test to pass." | Fix the bug or explain the legitimate test change in `brief.json` `test_changes` for the user. |
| "The tests pass, so they test the change." | Run `flow mutate`: it breaks the changed lines and shows which breaks no test caught. |
| "Sending the diff to another reviewer is harmless." | Use only the reviewers in `flow settings`, or ask the user once before the first external one. |
| "I can save a turn by pushing or opening the PR now." | Stop where `flow start` says so. Push, open a PR or write to a ticket only after the user's explicit yes. |

## Rules for every stage

- Stop for the user where `flow start` says so. Commit only after they approve the plan, on a work branch. Without a plan, ask once before committing.
- The user's words come first, then the project's rules, then this skill.
- Stay inside the task. List other problems you notice and leave them alone.
- Write a comment only for what the code cannot show, such as a workaround or a hidden rule.
- Say plainly what you could not check.
- Limits and reviewers come from `flow settings`. Change `.triplepstack/settings.json` only when the user asks.
