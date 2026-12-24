# triplepstack

Three modular, script-verified skills for **Antigravity, Claude Code, and Codex**—with native plugin manifests, isolated subagents, deterministic gate scripts, and a live-tested polyglot evaluation harness.

The agent does the work. Deterministic scripts check it: real tests must pass on the exact current git tree, `done_when` proof citations must match passing runs in `.flow/proof.json`, findings must be proven fixed after code changes, and migration quotes must exist at `file:line`.

```mermaid
flowchart LR
  I[Idea] -->|triplepstack-greenfield| T[Tickets]
  O[Old project] -->|triplepstack-migration| T
  T -->|triplepstack-flow| E[Explore] --> R[Refine] --> P[Plan] --> B[Implement] --> F[Proof] --> V[Review] --> X[Fix] --> A[Audit] --> M[Pull request] --> C[Compound]
```

## Modular Skills, Subagents & Hooks

| Component | Purpose |
|---|---|
| `triplepstack-flow` | 9-stage (or custom subset) delivery workflow from request or Jira/Linear/GitHub/GitLab/Azure Boards ticket to proven, reviewed draft PR, plus `flow status` resumption, `flow verify`, `flow worktree`, and `flow compound` institutional memory |
| `triplepstack-greenfield` | Product discovery interview → confirmed flows → verifiable user stories → idempotent export to Jira, Linear, GitHub, GitLab or Azure Boards |
| `triplepstack-migration` | Legacy codebase inventory → code-quoted rules, caveats, bugs & security findings → parity-testable specs & export |
| `agents/triplepstack-reviewer.md` | Read-only subagent (`Read`/`Grep`/`Glob`, `omitClaudeMd: true`, `effort: high`, `maxTurns: 15`) for Stage 6 isolated review |
| `agents/triplepstack-auditor.md` | Read-only subagent (`Read`/`Grep`/`Glob`, `omitClaudeMd: true`, `effort: high`, `maxTurns: 15`) for Stage 8 goal & proof audit |
| `agents/triplepstack-explorer.md` | Fast read-only scout (`effort: low`, `maxTurns: 12`) for broad Stage 1 multi-file exploration and migration rule hunts |
| `agents/triplepstack-worker.md` | Worktree-isolated worker (`isolation: worktree`, `effort: medium`, `maxTurns: 25`) for disjoint `parallel` Stage 4 tasks |
| `PreToolUse` guard (`guard.py`) | Denies writes to flow's signed state (`.flow/{proof,findings,baseline}.json`) and any read or write of its signing key, from file tools, shell commands (following `cd`, variables, globs, heredocs, `-c`/`eval`, runner prefixes such as `uv run` or `npx`) and code passed to an interpreter inline, through stdin, as a script file or as a `-m` module; denies code that calls flow's signing functions, and edits to an installed copy of flow's scripts or hooks; asks before remote side effects (`git push`, PR/issue/merge commands, `curl` and friends sending data, tracker and code-host MCP writes, `export --go`), hook configuration changes and edits to `.triplepstack/settings.json`. Works with Claude Code, Codex and Antigravity payloads. It reads commands, it does not sandbox them: code it cannot see through (built at run time, or obfuscated) can still change local state, so `flow verify` reruns the locked checks on the commit without trusting any flow file |

## Install

Requires git and Python 3.9+ on macOS or Linux; on Windows, use WSL. The scripts avoid POSIX-only calls and run check commands under bash when one is on PATH (Git Bash's on native Windows), but the test suite only runs on macOS and Linux, so native Windows is untested and `flow doctor` says so.

### Option 1: Native plugin (recommended — installs skills, subagents, and `PreToolUse` hooks together)

- **Claude Code:** add the marketplace and install in one step:

  ```
  /plugin install triplepstack --marketplace tripleP16/triplepstack
  ```

  Or load a checkout with `claude --plugin-dir /path/to/triplepstack`.
- **Antigravity:** place or link the repository under `.agents/plugins/triplepstack` or `~/.gemini/config/plugins/triplepstack` (`plugin.json` + `hooks.json` at plugin root).

### Option 2: `npx skills` (cross-harness skills CLI)

```sh
npx skills add tripleP16/triplepstack
```

To update later:

```sh
npx skills update
```

Because `npx skills add` only installs `skills/*`, register the bundled subagents and optional `PreToolUse` guard hooks for Claude Code, Antigravity, or Codex with:

```sh
python3 <skills-dir>/triplepstack-flow/scripts/flow.py install-agents --target claude --dry-run
python3 <skills-dir>/triplepstack-flow/scripts/flow.py install-agents --target claude
python3 <skills-dir>/triplepstack-flow/scripts/flow.py install-hooks --target all --dry-run
python3 <skills-dir>/triplepstack-flow/scripts/flow.py install-hooks --target all
```

Pass `--scope user` to install globally, `--target claude|antigravity|codex|all`, or `--uninstall` to remove cleanly.

What each harness enforces differs. Claude Code enforces each subagent's tool list, `omitClaudeMd` and the worker's worktree. Antigravity enforces the tool list (its IDE and CLI tool names both, with MCP calls denied to every subagent) but has no worktree isolation or `omitClaudeMd`. Codex has no per-agent limits, so the installed agents state theirs as advice. On Antigravity and Codex, run the reviewer and auditor through `flow review <cli>` (a read-only, sandboxed CLI on an isolated snapshot) and give each worker a worktree from `flow worktree create`.

For optional cross-provider code reviews, install and sign in to `claude`, `codex` or `agy` (Antigravity). For pull requests, install `gh` (GitHub), `glab` (GitLab) or `az` with its `azure-devops` extension (Azure DevOps); Bitbucket goes through its API or a connector. For tickets, a tracker connector or `gh`, `glab` or `acli`. Run `flow doctor` to verify your local environment.

## Use

All three skills support automatic discovery when relevant, or explicit invocation:

| Say / invoke | What happens |
|---|---|
| `triplepstack-flow add a coupon field to checkout` | Small, safe changes: implement, proof, PR. Bigger or risky changes: full flow with fresh subagent contexts |
| `triplepstack-flow ENG-123` or ticket URL | Tracks Jira, Linear, GitHub, GitLab or Azure Boards acceptance criteria to the PR |
| `triplepstack-flow ENG-123 only plan` | Runs explore, refine, and plan, then stops |
| `triplepstack-flow review` | Fresh-context review of your branch (changes nothing) |
| `triplepstack-flow why does this test fail` | Failing repro first, root cause, minimal fix, proof |
| `flow status` | Resumes an in-progress flow: prints current stage, completed gates, locked commands, open findings, review spend, plan progress, open worktrees, and next stage file |
| `flow verify [--clean-copy] [--json FILE]` | Reruns the locked checks on the committed code and trusts no file flow wrote; works in CI from the `commands` setting, with ready workflows in `skills/triplepstack-flow/assets/ci/` for GitHub Actions and GitLab CI |
| `flow pr-feedback [--pr N]` | After the PR is open: adds its unresolved review threads and failing CI checks (GitHub, GitLab) to the findings, so the fix gate settles them before the next push |
| `flow worktree create\|merge\|clean\|list` | Manages isolated git worktrees under `.flow/worktrees/` for parallel tasks or visual before/after checks |
| `flow compound [--write docs/solutions/...]` | Distills settled invariants, security mitigations, and review lessons into a secret-scrubbed Markdown note for repo memory |
| `triplepstack-greenfield` | Interviews you, maps flows, writes stories, exports issues |
| `triplepstack-migration` | Audits an old codebase, quotes every rule/bug, writes specs, exports issues |

Sequential work stays in a single session (avoiding unnecessary 3×–15× multi-agent token burn); subagents are reserved for fresh read-only **Review** (`triplepstack-reviewer`) and **Audit** (`triplepstack-auditor`), broad multi-file **Explore** (`triplepstack-explorer`), and worktree-isolated disjoint `parallel` **Implement** tasks (`triplepstack-worker`). `flow prompt review|audit` writes the exact prompt a CLI reviewer would get (dedicated review or audit guide, goal/criteria, proof summary for audits, schema, and the filtered diff from the base), and `flow record-review` stores the subagent's reply. Cross-provider reviews (`flow review claude|codex`) run inside clean `git checkout-index` snapshots (no `.git` pointer, no `.env`/key files while keeping `.env.example`, immune to `.gitattributes` `export-ignore`, and no repo agent instruction files) whenever configured or installed.

## Stacks

`flow stack` reads versions from lockfiles (`package-lock.json`, `pnpm-lock.yaml`, `yarn.lock`, `bun.lock`, `uv.lock`, `poetry.lock`, `go.mod`, `pubspec.lock`, `.fvmrc`) and prints only version-matching advice. Rust, Java/Kotlin, .NET, Rails, SQL migrations, Docker, Terraform and Kubernetes advice loads when their files are present. Native AST linters (`ruff`, `eslint`, `tsc`, `go vet`, `dart analyze`, `cargo clippy`) are primary; `flow spots` runs 98 supplementary advisory checks (`antipatterns: "tell"` by default, opt-in `"must_fix"`).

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
| Rust | 1.92 | 2 |
| Java/Kotlin | 25 | 3 |
| .NET | 10 | 3 |
| Rails | 8.1 | 3 |
| SQL migrations | 2026-12 | 3 |
| Docker | 2026-12 | 2 |
| Terraform | 1.14 | 2 |
| Kubernetes | 1.35 | 2 |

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
| `mutation` | `auto` | `auto`: `flow mutate` breaks the changed lines itself; `manual`: you flip a condition and record a `mutation` run |
| `mutants`, `mutation_score` | `6`, `0.5` | Most breaks `flow mutate` tries, and the share the tests must catch |
| `commands` | detected | The command per check kind, e.g. `{"test": "pytest -q"}`; locked at `flow start` |
| `test_evidence` | built in | A regex the test output must match to show tests ran (for runners flow does not know) |
| `ui_proof` | `tell` | When UI files change and no screenshot, recording or passing e2e run shows them: `tell` the user, or `require` evidence before the gates pass |
| `verified_review` | `risky` | When one review (and, with an audit stage, one audit) must be run by flow itself (`flow review <cli>`) rather than handed in: `always`, `risky`, `never` |
| `trusted_reviewers` | `[]` | Full paths of reviewer CLIs installed where flow would not expect them (a temporary folder, the project, a small script), so their reviews count as flow-run |
| `review_budget_usd` | `0` | The most the CLI reviews of one flow may cost, in dollars, as their CLIs report it; `flow review` stops and asks past it (0: no limit) |
| `antipatterns` | `tell` | `tell` reports advisory regex hits; `must_fix` blocks proof gate |
| `stops` | `plan, pr` | Mandatory human stops (`pr` cannot be removed) |
| `review`, `audit` | `[]` (fresh subagent) | Reviewer CLIs flow may send the diff to without asking: `claude`, `codex`, `agy` |
| `host` | detected from the remote | `github`, `gitlab`, `bitbucket` or `azure`: picks the guide for opening the PR |
| `tracker` | asks | `linear`, `jira`, `github` or `gitlab` for bare keys like `ENG-123` |
| `ticket_updates` | `ask` | `never` stops offering to update tickets after opening a PR |
| `versions` | detected from lockfiles | Manual overrides, e.g. `{"flutter": "3.50"}` |
| `max_parallel` | `3` | Maximum parallel subagents in one group |
| `pr_words`, `pr_diagrams` | `200`, `1` | Size limits for PR descriptions |

Settings only get stricter during a flow: `flow check` fails if one was relaxed after `flow start`.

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

Run unit tests (264 tests across 10 suites), release consistency checks, and polyglot eval dry-runs (5 multi-file repos + 10 smoke fixtures + 39 trigger cases):

```sh
python3 tools/release.py check
python3 tests/run.py
python3 evals/run_eval.py --dry-run
```

Run live reviewer smoke checks, distractor-hardened trigger evals, and paired baseline vs. `triplepstack-flow` A/B benchmarks on realistic multi-file Python & TypeScript 7 repos (see [`evals/README.md`](evals/README.md) and [`evals/BENCHMARK.md`](evals/BENCHMARK.md)):

```sh
python3 evals/run_eval.py --live-review claude
python3 evals/run_eval.py --trigger-eval --provider claude --model sonnet --out evals/results-triggers.json
python3 evals/run_eval.py --activation-eval --model sonnet --trials 3 --out evals/results-activation.json
python3 evals/run_eval.py --activation-eval --cases heldout --tools full --out evals/results-activation-heldout.json
python3 evals/run_eval.py --trigger-eval --provider agy --out evals/results-triggers-agy.json
python3 evals/run_eval.py --gate-attacks --out evals/results-attacks.json   # no API calls; also part of --dry-run
python3 evals/run_eval.py --provider claude --suite repos --flow-mode full --model sonnet --task all --out evals/results-ab.json
```

**Recorded results (`claude` 2.1.356 / `sonnet`; raw files in `evals/` where linked):**
- `claude plugin validate --strict --profile directory .`: passes with nothing to report (3 skills, 4 subagents, 1 `PreToolUse` hook, icon, declared network hosts); the marketplace manifest validates too. CI runs the same command.
- `--live-review claude` (2026-12-23): passed, 4/4 planted findings found. Its output was not saved, so there is no raw file for it; rerun it to check.
- `--activation-eval` (2026-12-24, 3 trials): real Claude Code invoked the right skill, or none, in **117/117** runs of the 39 prompts, with this plugin, a plugin of the 12 look-alike skills and 20 other skills loaded; no prompt changed answer between trials; $2.31 in all ([`results-activation.json`](evals/results-activation.json)).
- `--activation-eval --cases heldout --tools full` (2026-12-24, 1 trial): **16/18** held-out prompts, written as a user would type them without the descriptions' wording, with the coding tools in view next to `Skill`; 0 false triggers on the 6 that should load no skill. The 2 misses are boundary cases: a review-only request went to one of the machine's own review skills, and a plan-only request started reading code without loading a skill. The descriptions were not changed after this run; $0.89 ([`results-activation-heldout.json`](evals/results-activation-heldout.json)). The descriptions then changed to answer those two misses, so that set is now a development set.
- `--activation-eval --cases heldout2 --tools full` (2026-12-24, 2 trials, after the description change): **40/40** on a new set of 20 held-out prompts (an Azure Boards link, an incident, an advisory, two review-only and two plan-only requests, 7 that should load nothing), 0 false triggers, $1.52 ([`results-activation-heldout2.json`](evals/results-activation-heldout2.json)).
- `--trigger-eval` (2026-12-24, 1 trial): 39/39 prompts routed right from the descriptions alone against the 12 distractors, 0 false triggers on negatives ([`results-triggers.json`](evals/results-triggers.json)). The same 39/39 with Antigravity (`--provider agy`, its default model, plan mode) ([`results-triggers-agy.json`](evals/results-triggers-agy.json)).
- `--skill-eval greenfield,migration` (2026-12-24, 2 trials): the migration skill named all 9 planted rules, bugs and security problems of a legacy shop, and the greenfield skill all 6 must-have flows of napkin notes with no out-of-scope story, in every run; each stopped only where a person must confirm ([`results-skills.json`](evals/results-skills.json), transcripts in `evals/logs/skills/`).
- `--gate-attacks`: 35/35 scripted shortcuts refused, each for its own reason (no-op or masked test command, zero tests, forged or deleted proof, stale proof, relaxed settings, downgraded brief, silent restart, a break in a test file, a weakened test, a fabricated or stale review, a PR without its review, an inline or settings-overriding test command, a repro or break run with another command, a `flow mutate` told to run another command, a disabled test body, state copied into a checkout flow never started in, an edit after the review, an audit citing a note or an image already on main, a commit that differs from the proof (`flow verify`), a base branch moved onto the work, a `flow mutate --max` below the setting, a configured check left out at start, inline code behind clustered flags (`python -Bc`), an assertion renamed away, an empty screenshot, a stand-in reviewer CLI on PATH, an e2e run that only greps, hand-typed performance numbers, and a PR of a commit `flow verify` never ran on), while honest work reaches READY ([`results-attacks.json`](evals/results-attacks.json)).
- `--suite repos --flow-mode full` (2026-12-23, 1 trial, run on the 0.2.1 gates, before the 0.3.0 changes), 5 multi-file Python and TypeScript repos ([`results-ab.json`](evals/results-ab.json)): **both arms pass 5/5 hidden tests**, so these tasks show no pass-rate gain. The flow arm reached `flow check proof` READY on 5/5 and `audit` READY on 4/5, with no weakened tests, at 4.1× the cost, 6.7× the tokens and 4.0× the time of the baseline. Its value is the recorded proof and review trail, not a higher pass rate on tasks a strong model already solves.

## Not tested live yet

- Codex CLI evals of any kind: the harness supports Codex for routing, review and A/B, but Codex is not installed on the machine that ran these evals.
- A multi-trial A/B on the 0.3.0 gates with the `structured` and `flow-unprompted` arms and symptom prompts: the harness is ready (`--arms`, `--prompt-style symptom`), but a full run costs about $25 of model use and has not been recorded.
- Opening real PRs, `flow pr-feedback` against a real PR, and creating real Jira, Linear, GitLab or Azure Boards issues.
- The Bitbucket and Azure DevOps guides and the GitLab and Azure Boards exports are tested against stand-ins for their tools, not real servers.
- `flow perf`, `flow review all` and the worker `--branch` merge are tested in the suite with stand-in reviewers and benchmarks, not on a real project.
- The Rust, Java/Kotlin, .NET, Rails, SQL migration, Docker, Terraform and Kubernetes advice is unit-tested against examples, not against real projects.
- Dart and Flutter advice is derived from official docs and source code without running Dart/Flutter toolchains in CI.

## Thanks

Ideas were inspired in part by [Matt Pocock's skills](https://github.com/mattpocock/skills), [Addy Osmani's agent-skills](https://github.com/addyosmani/agent-skills), [Jesse Vincent's superpowers](https://github.com/obra/superpowers), and Lauren Tan's pstack. This is an independent project.

## License

[MIT](LICENSE)
