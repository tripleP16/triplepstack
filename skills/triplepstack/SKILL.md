---
name: triplepstack
description: Takes a code change from a request, or a Jira, Linear or GitHub ticket, to a proven, reviewed pull or merge request, or runs any one step of that. Also turns an idea into user stories (greenfield) and an old project into migration specs. Use only when the user asks for triplepstack by name.
metadata:
  version: "0.1.0"
---

# triplepstack

Run the whole flow, one stage, or any mix the user asks for.

**Two jobs come before any code.** If the user asks for one of them, follow its guide instead of this page:

| The user says | Follow |
|---|---|
| greenfield, a new product, "interview me" | `greenfield/guide.md`: interview, flows, user stories, export |
| migration, rewrite, "study the old project" | `migration/guide.md`: inventory, caveats and bugs, specs, export |

Open a stage file only when you reach it, because everything you open stays in the conversation.

`flow` below means `python3 <this folder>/scripts/flow.py`, run inside the project.

## Start

1. If the request holds a Jira, Linear or GitHub ticket, as a key or a link, run `flow ticket '<key or link>'` before anything else and follow the file it names.
2. Run `flow detect`, then `flow stack`. It prints the advice that fits the versions this project uses. Follow it in every stage. If there is none, tell the user in one line and use the project's own commands.
3. Choose what to run from the user's words:

| The user says | Run |
|---|---|
| nothing about steps, or only a ticket: small change | `--mode small`: implement, proof, pr |
| nothing about steps, or only a ticket: anything else | `--mode full`: all nine |
| debug, or "why does this fail" | `--mode debug`: explore, implement, proof |
| plan, or explore | `--mode plan`: explore, refine, plan |
| review | `--mode review`: only reports, changes nothing |
| other steps, "skip audit", "from proof on" | `--stages proof,review,pr`, with exactly the ones they want |

4. Run `flow start --goal "<one sentence>" --kind <feature|bug|refactor> --mode <mode> --check <lint|types|test|build>`, repeating `--check` for each kind the project has. Add `--ticket` if there is one, and `--risk` for each risk below. It lists the stage files to follow, in order.
5. Tell the user in one line what will run and why.

**Small** means one clear result, under 50 changed lines, and no **risk:** login, permissions, sessions, cryptography, user input, personal data, payments, files, concurrency, data migrations, new dependencies.

If the user skips a stage, do as they say. If that leaves a risky change without a review, mention it once.

## Gates

`flow check <refine|plan|proof|fix|audit|pr>` ends the stage of that name. It only asks for stages that are part of this run. Run a gate only if its stage was chosen.

## Rules for every stage

- A gate is passed when the script prints READY. Fix the cause it names. Editing `.flow/proof.json` or a finding just to pass is cheating the user.
- Stop for the user where `flow start` says so. Commit only after they approve the plan, on a work branch. Without a plan, ask once before committing. Never push, or write in the ticket, without a yes.
- The user's words come first, then the project's rules, then this skill.
- Stay inside the task. List other problems you notice and leave them alone.
- Write a comment only for what the code cannot show, such as a workaround or a hidden rule.
- Say plainly what you could not check.
- Limits and reviewers come from `flow settings`. Change `.triplepstack/settings.json` only when the user asks.
