# triplepstack

Three modular, script-verified skills for **Antigravity, Claude Code, and Codex**—with deterministic gate scripts and an empirical A/B eval harness.

The agent does the work. Deterministic scripts check it: real tests must pass on the exact current git tree, findings must be proven fixed after code changes, and migration quotes must exist at `file:line`.

```mermaid
flowchart LR
  I[Idea] -->|triplepstack-greenfield| T[Tickets]
  O[Old project] -->|triplepstack-migration| T
  T -->|triplepstack-flow| E[Explore] --> R[Refine] --> P[Plan] --> B[Implement] --> F[Proof] --> V[Review] --> X[Fix] --> A[Audit] --> M[Pull request]
```

## Modular Skills & Agents

| Component | Purpose |
|---|---|
| `triplepstack-flow` | 9-stage (or custom subset) delivery workflow from request or Jira/Linear/GitHub ticket to proven, reviewed PR, with `flow status` session resumption |
| `triplepstack-greenfield` | Product discovery interview → confirmed flows → verifiable user stories → idempotent tracker export |
| `triplepstack-migration` | Legacy codebase inventory → code-quoted rules, caveats, bugs & security findings → parity-testable specs & export |
| `agents/triplepstack-reviewer.md` | Read-only subagent (`Read`/`Grep`/`Glob`, `omitClaudeMd: true`, `effort: high`, `maxTurns: 15`) for Stage 6 isolated review |
| `agents/triplepstack-auditor.md` | Read-only subagent (`Read`/`Grep`/`Glob`, `omitClaudeMd: true`, `effort: high`, `maxTurns: 15`) for Stage 8 goal & proof audit |
| `agents/triplepstack-explorer.md` | Fast read-only scout (`model: haiku`, `effort: low`, `maxTurns: 12`) for broad Stage 1 multi-file exploration |
| `agents/triplepstack-worker.md` | Worktree-isolated worker (`isolation: worktree`, `effort: medium`, `maxTurns: 25`) for disjoint `parallel` Stage 4 tasks |

## Install

Requires git and Python 3.9+ (macOS, Linux, or Windows via WSL).

```sh
npx skills add tripleP16/triplepstack
```

To update later:

```sh
npx skills update
```

For optional cross-provider code reviews, install and sign in to `claude` or `codex`. For pull requests, install `gh` or `glab`. Run `flow doctor` to verify your local environment.

For optional harness-level `PreToolUse` guardrails in Claude Code (`.claude/settings.local.json`) and Antigravity (`.agents/hooks.json`)—blocking direct writes to `.flow/proof.json` and `.flow/findings.json` and prompting before `git push`, `gh pr create`, `glab mr create`, and `export --go`—run:

```sh
python3 <skills-dir>/triplepstack-flow/scripts/flow.py install-hooks --dry-run
python3 <skills-dir>/triplepstack-flow/scripts/flow.py install-hooks
```

Pass `--scope user` to install globally, `--target claude|antigravity` to target one harness, or `--uninstall` to remove cleanly.

## Use

All three skills support automatic discovery when relevant, or explicit invocation:

| Say / invoke | What happens |
|---|---|
| `triplepstack-flow add a coupon field to checkout` | Small, safe changes: implement, proof, PR. Bigger or risky changes: full flow with fresh subagent contexts |
| `triplepstack-flow ENG-123` or ticket URL | Tracks Jira, Linear, or GitHub acceptance criteria to the PR |
| `triplepstack-flow ENG-123 only plan` | Runs explore, refine, and plan, then stops |
| `triplepstack-flow review` | Fresh-context review of your branch (changes nothing) |
| `triplepstack-flow why does this test fail` | Failing repro first, root cause, minimal fix, proof |
| `flow status` | Resumes an in-progress flow: prints current stage, completed gates, open findings, and next stage file |
| `triplepstack-greenfield` | Interviews you, maps flows, writes stories, exports issues |
| `triplepstack-migration` | Audits an old codebase, quotes every rule/bug, writes specs, exports issues |

Sequential work stays in a single session (avoiding unnecessary 3×–15× multi-agent token burn); subagents are reserved for fresh read-only **Review** (`triplepstack-reviewer`) and **Audit** (`triplepstack-auditor`), broad multi-file **Explore** (`triplepstack-explorer`), and worktree-isolated disjoint `parallel` **Implement** tasks (`triplepstack-worker`). `flow prompt review|audit` writes the exact prompt a CLI reviewer would get (dedicated review or audit guide, goal/criteria, proof summary for audits, schema, and the filtered diff from the base), and `flow record-review` stores the subagent's reply. Cross-provider reviews (`flow review claude|codex`) run inside clean `git archive` snapshots (no `.git` pointer back to your repo, no `.env`/key files, and no repo agent instruction files) whenever configured or installed.

## Stacks

`flow stack` reads versions from lockfiles (`package-lock.json`, `pnpm-lock.yaml`, `yarn.lock`, `bun.lock`, `uv.lock`, `poetry.lock`, `go.mod`, `pubspec.lock`, `.fvmrc`) and prints only version-matching advice. Native AST linters (`ruff`, `eslint`, `tsc`, `go vet`, `dart analyze`) are primary; `flow spots` runs 78 supplementary advisory checks (`antipatterns: "tell"` by default, opt-in `"must_fix"`).

| Stack | Advice checked up to | Checks |
|---|---|---|
| TypeScript | 7.1.2 | 5 |
| React | 19.3.1 | 6 |
| Next.js | 16.5.2 | 5 |
| Vue | 3.5.48 | 8 |
| Nuxt | 4.7.1 | 7 |
| Python | 3.15 | 11 |
| Django | 6.1.4 | 9 |
| FastAPI | 0.168.4 | 6 |
| Go | 1.26 | 7 |
| Dart | 3.14 | 4 |
| Flutter | 3.50 | 10 |

**Add your own:** copy [`TEMPLATE.md`](skills/triplepstack-flow/flavors/stacks/TEMPLATE.md) to `~/.triplepstack/flavors/<stack>.md` or `.triplepstack/flavors/<stack>.md`.

## Settings

Put overrides in `~/.triplepstack/settings.json` (global) or `.triplepstack/settings.json` (project, wins):

```json
{ "tracker": "linear", "review": ["claude", "codex"], "audit": ["codex"], "antipatterns": "must_fix" }
```

| Setting | Default | Meaning |
|---|---|---|
| `must_fix` | `blocker, hard, medium, soft` | Findings that must be fixed or proven false |
| `could_share` | `0.0` | Share of optional `could` findings required (`0.0` = optional) |
| `small_lines` | `50` | Most changed lines, outside tests, for the `small` mode |
| `max_rounds` | `2` | Review rounds and audit rounds allowed before the user decides |
| `break_tests` | `full` | When a mutation run must catch a deliberate break: `always`, `full` (not in `small`), `never` |
| `antipatterns` | `tell` | `tell` reports advisory regex hits; `must_fix` blocks proof gate |
| `stops` | `plan, pr` | Mandatory human stops (`pr` cannot be removed) |
| `review`, `audit` | `[]` (fresh subagent) | Optional cross-provider CLIs: `claude`, `codex` |
| `tracker` | asks | `linear`, `jira`, or `github` for bare keys like `ENG-123` |
| `ticket_updates` | `ask` | `never` stops offering to update tickets after opening a PR |
| `versions` | detected from lockfiles | Manual overrides, e.g. `{"flutter": "3.50"}` |
| `max_parallel` | `3` | Maximum parallel subagents in one group |
| `pr_words`, `pr_diagrams` | `200`, `1` | Size limits for PR descriptions |

## Versions

```sh
# Replace <skills-dir> with your install location (e.g. ~/.agents/skills or .agents/skills)
python3 <skills-dir>/triplepstack-flow/scripts/flow.py version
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

Run live reviewer smoke checks, skill trigger/routing evals, and baseline vs. `triplepstack-flow` A/B benchmarks with token/cost telemetry (see [`evals/README.md`](evals/README.md)):

```sh
python3 evals/run_eval.py --live-review claude
python3 evals/run_eval.py --trigger-eval --provider claude --out evals/triggers-results.json
python3 evals/run_eval.py --provider claude --task all --trials 3 --out evals/results.json
```

## Not tested live yet

- Live A/B eval trajectories across `claude` and `codex`, opening real PRs, and creating real Jira/Linear tickets (automated CI runs unit tests + `evals/run_eval.py --dry-run`; run `--live-review` and `--provider` locally with authenticated CLIs before tagging `1.0.0`).
- Dart and Flutter advice is derived from official docs and source code without running Dart/Flutter toolchains in CI.

## Thanks

Ideas were inspired in part by [Matt Pocock's skills](https://github.com/mattpocock/skills), [Addy Osmani's agent-skills](https://github.com/addyosmani/agent-skills), [Jesse Vincent's superpowers](https://github.com/obra/superpowers), and Lauren Tan's pstack. This is an independent project.

## License

[MIT](LICENSE)
