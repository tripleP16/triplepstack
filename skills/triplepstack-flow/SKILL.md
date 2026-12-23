---
name: triplepstack-flow
description: Script-verified delivery flow from a request or a Jira, Linear or GitHub ticket to a proven, reviewed draft PR. Use when implementing a ticket, shipping a code change to a PR, fixing a bug test-first, planning a change, or reviewing a branch.
license: MIT
compatibility: Requires git and Python 3.9+ (optional gh, glab, acli, claude, codex, or tracker MCP).
metadata:
  version: "0.2.1"
---

# triplepstack-flow

Run the whole flow, one stage, or any mix the user asks for.

Open a stage file only when you reach it, because everything you open stays in the conversation. Default to a single session—multi-agent runs multiply token cost. Use subagents only where isolation pays off: fresh read-only verifiers (`triplepstack-reviewer` / `triplepstack-auditor`) for **Review** and **Audit**, `triplepstack-explorer` for broad multi-file **Explore** searches, and worktree-isolated `triplepstack-worker` agents for disjoint `parallel` **Implement** tasks.

`flow` below means `python3 <this folder>/scripts/flow.py`, run inside the project.

## Start

If you are resuming work in a repository that may already have `.flow/brief.json` (for example after a break or context compaction), run `flow status` first to see the current stage, completed gates, open findings, and the next stage file—do **not** run `flow start` again.

For a new piece of work, run `flow start` exactly once: it moves everything already in `.flow/` to `.flow/old/`, so anything written before it is set aside.

1. If the request holds a Jira, Linear or GitHub ticket, as a key or a link, run `flow ticket '<key or link>'` and do the **Read** part of `stages/0-ticket.md`.
2. Run `flow detect`, then `flow stack`. It prints the version-filtered advice for this project. Follow it in every stage, and prefer the project's native AST linters (`ruff`, `eslint`, `tsc`, `go vet`, `dart analyze`) as the primary static check. If no stack flavor matches, tell the user in one line and use the project's own commands.
3. Choose what to run from the user's words, and from the ticket if there is one:

| The user says | Run |
|---|---|
| nothing about steps, or only a ticket: small change | `--mode small`: implement, proof, pr |
| nothing about steps, or only a ticket: anything else | `--mode full`: all nine |
| debug, or "why does this fail" | `--mode debug --kind bug`: explore, implement, proof |
| plan, or explore | `--mode plan`: explore, refine, plan |
| review | `--mode review`: only reports, changes nothing |
| other steps, "skip audit", "from proof on" | `--stages proof,review,pr`, with exactly the ones they want |

   **Small** means one clear result, at most `small_lines` changed lines outside tests (50 by default, in `flow settings`), and no **risk:** login, permissions, sessions, cryptography, user input, personal data, payments, files, concurrency, data migrations, new dependencies.

4. Run `flow start --goal "<one sentence>" --kind <feature|bug|refactor> --mode <mode> --check <lint|types|test|build>`, repeating `--check` for each real check kind the project has. Add `--ticket <key or link>` if there is one, and `--risk` for each risk above. It lists the stage files to follow, in order.
5. With a ticket, do the **Record** part of `stages/0-ticket.md`.
6. Tell the user in one line what will run and why.

If the user skips a stage, do as they say. If that leaves a risky change without a review, mention it once.

## Gates

`flow check <refine|plan|proof|fix|audit|pr>` ends the stage of that name, for the stages chosen in this run. A gate is passed when it prints READY. Otherwise fix the cause it names and run it again.

Record proof only through `flow run`, and update review findings only through `flow mark <ID> <fixed|rejected|skipped> --note "<proof>"`. `.flow/proof.json`, `.flow/findings.json`, and `.flow/baseline.json` are written by the script alone; never downgrade `kind`, `checks`, `risk`, `size`, `stages`, or `tickets` in `brief.json` after `flow start`. If installed via `npx skills add` rather than a native plugin, run `flow install-agents` and `flow install-hooks` to register the subagents and `PreToolUse` guardrails.

## Anti-rationalization

| Temptation | Required action |
|---|---|
| "This change is too small to run tests or check callers." | Run the real check command through `flow run`. Never substitute a no-op command. |
| "I already read the bug, no need for a failing repro." | Capture a failing `flow run --kind repro --keep-going` before editing code. |
| "The reviewer finding is probably a false positive." | Read the exact file, callers, and tests before rejecting with concrete `file:line` proof. |
| "I'll just loosen or skip this flaky test to pass." | Fix the bug or explain the legitimate test change in `brief.json` `test_changes` for the user. |
| "I can save a turn by pushing or opening the PR now." | Stop where `flow start` says so. Push, open a PR or write to a ticket only after the user's explicit yes. |

## Rules for every stage

- Stop for the user where `flow start` says so. Commit only after they approve the plan, on a work branch. Without a plan, ask once before committing.
- The user's words come first, then the project's rules, then this skill.
- Stay inside the task. List other problems you notice and leave them alone.
- Write a comment only for what the code cannot show, such as a workaround or a hidden rule.
- Say plainly what you could not check.
- Limits and reviewers come from `flow settings`. Change `.triplepstack/settings.json` only when the user asks.
