# triplepstack

Three modular, script-verified skills for **Claude Code, Codex, and Gemini**—plus a tamper-resistant `PreToolUse` hook and an empirical A/B eval harness.

The agent does the work. Deterministic scripts check it: real tests must pass on the exact current git tree, findings must be proven fixed after code changes, and migration quotes must exist at `file:line`.

```mermaid
flowchart LR
  I[Idea] -->|triplepstack-greenfield| T[Tickets]
  O[Old project] -->|triplepstack-migration| T
  T -->|triplepstack-flow| E[Explore] --> R[Refine] --> P[Plan] --> B[Implement] --> F[Proof] --> V[Review] --> X[Fix] --> A[Audit] --> M[Pull request]
```

## Modular Skills

| Skill | Purpose |
|---|---|
| `triplepstack-flow` | 9-stage (or custom subset) delivery workflow from request or Jira/Linear/GitHub ticket to proven, reviewed PR |
| `triplepstack-greenfield` | Product discovery interview → confirmed flows → verifiable user stories → idempotent tracker export |
| `triplepstack-migration` | Legacy codebase inventory → code-quoted rules, caveats, bugs & security findings → parity-testable specs & export |

## Install

You need git and Python 3.9 or newer.

### Option A: `skills.sh` (install all or one skill)

```sh
npx skills add tripleP16/triplepstack
```

### Option B: Claude Code Plugin (includes `PreToolUse` guard hook)

This repository includes `.claude-plugin/plugin.json` and `hooks/hooks.json`, which wire the three skills and `hooks/guard.py` automatically in Claude Code.

### Option C: Local script install (Claude Code, Codex, Gemini)

```sh
git clone https://github.com/tripleP16/triplepstack.git
sh triplepstack/install.sh
```

This copies all three skills identically to `~/.claude/skills` and `~/.agents/skills`, backs up any previous monolithic `triplepstack` install to `~/.triplepstack/backup`, and copies the guard hook to `~/.triplepstack/hooks/`. Restart any open session.

For optional cross-provider code reviews, install and sign in to `claude`, `codex`, or `gemini`. For pull requests, install `gh` or `glab`.

## Tamper-Resistant Guard Hook

`hooks/guard.py` is a zero-dependency `PreToolUse` hook that:
- **Blocks (`deny`)** direct edits or shell writes to `.flow/proof.json` and `.flow/findings.json` (forcing all proof runs through `flow run` and finding updates through `flow mark` / `flow review` / `flow record-review`).
- **Requires confirmation (`ask`)** before `git push`, `gh pr create`, `glab mr create`, or `green.py`/`mig.py export --go`.

## Use

All three skills support automatic discovery when relevant, or explicit invocation:

| Say / invoke | What happens |
|---|---|
| `triplepstack-flow add a coupon field to checkout` | Small, safe changes: implement, proof, PR. Bigger or risky changes: full flow with fresh subagent contexts |
| `triplepstack-flow ENG-123` or ticket URL | Tracks Jira, Linear, or GitHub acceptance criteria to the PR |
| `triplepstack-flow ENG-123 only plan` | Runs explore, refine, and plan, then stops |
| `triplepstack-flow review` | Fresh-context review of your branch (changes nothing) |
| `triplepstack-flow why does this test fail` | Failing repro first, root cause, minimal fix, proof |
| `triplepstack-greenfield` | Interviews you, maps flows, writes stories, exports issues |
| `triplepstack-migration` | Audits an old codebase, quotes every rule/bug, writes specs, exports issues |

By default, Review and Audit use a **fresh read-only subagent** on your current provider (`flow record-review`)—no extra vendor subscriptions required. Cross-provider reviews (`flow review claude|codex|gemini`) run inside clean `git archive` snapshots (no `.git` pointer back to your repo and no `.env`/key files) whenever configured or installed.

## Stacks

`flow stack` reads versions from lockfiles and prints only version-matching advice. Native AST linters (`ruff`, `eslint`, `tsc`, `dart analyze`) are primary; `flow spots` runs 54 supplementary advisory checks (`antipatterns: "tell"` by default, opt-in `"must_fix"`).

| Stack | Advice checked up to | Checks |
|---|---|---|
| TypeScript | 7.1.2 | 5 |
| Vue | 3.5.48 | 8 |
| Nuxt | 4.7.1 | 7 |
| Python | 3.15 | 11 |
| Django | 6.1.4 | 9 |
| Dart | 3.14 | 4 |
| Flutter | 3.50 | 10 |

**Add your own:** copy [`TEMPLATE.md`](skills/triplepstack-flow/flavors/stacks/TEMPLATE.md) to `~/.triplepstack/flavors/<stack>.md` or `.triplepstack/flavors/<stack>.md`.

## Settings

Put overrides in `~/.triplepstack/settings.json` (global) or `.triplepstack/settings.json` (project, wins):

```json
{ "tracker": "linear", "review": ["claude", "codex"], "audit": ["gemini"], "antipatterns": "must_fix" }
```

| Setting | Default | Meaning |
|---|---|---|
| `must_fix` | `blocker, hard, medium, soft` | Findings that must be fixed or proven false |
| `could_share` | `0.0` | Share of optional `could` findings required (`0.0` = optional) |
| `antipatterns` | `tell` | `tell` reports advisory regex hits; `must_fix` blocks proof gate |
| `stops` | `plan, pr` | Mandatory human stops (`pr` cannot be removed) |
| `review`, `audit` | `[]` (fresh subagent) | Optional cross-provider CLIs: `claude`, `codex`, `gemini` |
| `tracker` | asks | `linear`, `jira`, or `github` for bare keys like `ENG-123` |
| `ticket_updates` | `ask` | `never` stops offering to update tickets after opening a PR |
| `versions` | detected from lockfiles | Manual overrides, e.g. `{"flutter": "3.50"}` |
| `max_parallel` | `3` | Maximum parallel subagents in one group |
| `pr_words`, `pr_diagrams` | `200`, `1` | Size limits for PR descriptions |

## Versions

```sh
python3 ~/.agents/skills/triplepstack-flow/scripts/flow.py version
```

Update:

```sh
cd triplepstack && git switch main && git pull && sh install.sh
```

| Number | Changes when |
|---|---|
| **Major** 1.x.x | Breaking changes to commands, skill layout, or default gates |
| **Minor** x.1.x | New skills, stages, stacks, settings, or framework versions |
| **Patch** x.x.1 | Bug fixes, false-positive fixes, clearer instructions |

## Testing & Empirical Evals

Run unit tests, release consistency checks, and eval fixture dry-runs:

```sh
python3 tools/release.py check
python3 tests/run.py
python3 evals/run_eval.py --dry-run
```

Run live provider smoke checks and baseline vs. `triplepstack-flow` A/B benchmarks (see [`evals/README.md`](evals/README.md)):

```sh
python3 evals/run_eval.py --live-review claude
python3 evals/run_eval.py --provider claude --task all --out evals/results.json
```

## Not tested live yet

- Live A/B eval trajectories across `claude`, `codex`, and `gemini`, opening real PRs, and creating real Jira/Linear tickets (automated CI runs unit tests + `evals/run_eval.py --dry-run`; run `--live-review` and `--provider` locally with authenticated CLIs before tagging `1.0.0`).
- Dart and Flutter advice is derived from official docs and source code without running Dart/Flutter toolchains in CI.

## Thanks

Ideas were inspired in part by [Matt Pocock's skills](https://github.com/mattpocock/skills), [Addy Osmani's agent-skills](https://github.com/addyosmani/agent-skills), [Jesse Vincent's superpowers](https://github.com/obra/superpowers), and Lauren Tan's pstack. This is an independent project.

## License

[MIT](LICENSE)
