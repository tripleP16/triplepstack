---
name: triplepstack-flow
description: Runs a script-verified engineering workflow (explore, refine, plan, implement, proof, review, fix, audit, PR) from a request or Jira, Linear, or GitHub ticket. Use when shipping non-trivial code changes, fixing bugs with proof, or running structured branch reviews.
metadata:
  version: "0.2.1"
---

# triplepstack-flow

Run the whole flow, one stage, or any mix the user asks for.

Open a stage file only when you reach it, because everything you open stays in the conversation. Whenever your tool supports subagents, run heavy stages (**Explore**, parallel **Implement** tasks, **Review**, and **Audit**) in fresh isolated contexts so early noise does not rot later judgment.

`flow` below means `python3 <this folder>/scripts/flow.py`, run inside the project.

## Start

1. If the request holds a Jira, Linear or GitHub ticket, as a key or a link, run `flow ticket '<key or link>'` before anything else and follow the file it names.
2. Run `flow detect`, then `flow stack`. It prints the version-filtered advice for this project. Follow it in every stage, and prefer the project's native AST linters (`ruff`, `eslint`, `tsc`, `dart analyze`) as the primary static check. If no stack flavor matches, tell the user in one line and use the project's own commands.
3. Choose what to run from the user's words:

| The user says | Run |
|---|---|
| nothing about steps, or only a ticket: small change | `--mode small`: implement, proof, pr |
| nothing about steps, or only a ticket: anything else | `--mode full`: all nine |
| debug, or "why does this fail" | `--mode debug`: explore, implement, proof |
| plan, or explore | `--mode plan`: explore, refine, plan |
| review | `--mode review`: only reports, changes nothing |
| other steps, "skip audit", "from proof on" | `--stages proof,review,pr`, with exactly the ones they want |

4. Run `flow start --goal "<one sentence>" --kind <feature|bug|refactor> --mode <mode> --check <lint|types|test|build>`, repeating `--check` for each real check kind the project has. Add `--ticket` if there is one, and `--risk` for each risk below. It lists the stage files to follow, in order.
5. Tell the user in one line what will run and why.

**Small** means one clear result, under 50 changed lines, and no **risk:** login, permissions, sessions, cryptography, user input, personal data, payments, files, concurrency, data migrations, new dependencies.

If the user skips a stage, do as they say. If that leaves a risky change without a review, mention it once.

## Gates

`flow check <refine|plan|proof|fix|audit|pr>` ends the stage of that name. It only asks for stages that are part of this run. Run a gate only if its stage was chosen.

Update review findings through `flow mark <ID> <fixed|rejected|skipped> --note "<proof>"`, and record proof only through `flow run`. Never edit `.flow/proof.json` or `.flow/findings.json` directly.

## Anti-rationalization

| Temptation | Required action |
|---|---|
| "This change is too small to run tests or check callers." | Run the real check command through `flow run`. Never substitute a no-op command. |
| "I already read the bug, no need for a failing repro." | Capture a failing `flow run --kind repro --keep-going` before editing code. |
| "The reviewer finding is probably a false positive." | Read the exact file, callers, and tests before rejecting with concrete `file:line` proof. |
| "I'll just loosen or skip this flaky test to pass." | Fix the bug or explain the legitimate test change in `brief.json` `test_changes` for the user. |
| "I can save a turn by pushing or opening the PR now." | Stop at `plan` and `pr` stops. Never push, open a PR, or write to a ticket without explicit user approval. |

## Rules for every stage

- A gate is passed when the script prints READY. Fix the cause it names.
- Stop for the user where `flow start` says so. Commit only after they approve the plan, on a work branch. Without a plan, ask once before committing. Never push, or write in the ticket, without a yes.
- The user's words come first, then the project's rules, then this skill.
- Stay inside the task. List other problems you notice and leave them alone.
- Write a comment only for what the code cannot show, such as a workaround or a hidden rule.
- Say plainly what you could not check.
- Limits and reviewers come from `flow settings`. Change `.triplepstack/settings.json` only when the user asks.
