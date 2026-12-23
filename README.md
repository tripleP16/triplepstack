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
| `triplepstack-flow` | 9-stage (or custom subset) delivery workflow from request or Jira/Linear/GitHub ticket to proven, reviewed draft PR, plus `flow status` resumption, `flow worktree`, and `flow compound` institutional memory |
| `triplepstack-greenfield` | Product discovery interview → confirmed flows → verifiable user stories → idempotent tracker export |
| `triplepstack-migration` | Legacy codebase inventory → code-quoted rules, caveats, bugs & security findings → parity-testable specs & export |
| `agents/triplepstack-reviewer.md` | Read-only subagent (`Read`/`Grep`/`Glob`, `omitClaudeMd: true`, `effort: high`, `maxTurns: 15`) for Stage 6 isolated review |
| `agents/triplepstack-auditor.md` | Read-only subagent (`Read`/`Grep`/`Glob`, `omitClaudeMd: true`, `effort: high`, `maxTurns: 15`) for Stage 8 goal & proof audit |
| `agents/triplepstack-explorer.md` | Fast read-only scout (`model: haiku`, `effort: low`, `maxTurns: 12`) for broad Stage 1 multi-file exploration |
| `agents/triplepstack-worker.md` | Worktree-isolated worker (`isolation: worktree`, `effort: medium`, `maxTurns: 25`) for disjoint `parallel` Stage 4 tasks |
| `PreToolUse` guard (`guard.py`) | Blocks direct writes to `.flow/{proof,findings,baseline}.json` and prompts before remote mutations (`git push`, `gh pr/issue create`, `gh/glab merge`, `acli jira workitem create`, `export --go`) |

## Install

Requires git and Python 3.9+ (macOS, Linux, or Windows via WSL).

### Option 1: Native plugin (recommended — installs skills, subagents, and `PreToolUse` hooks together)

- **Claude Code:** load directly with `claude --plugin-dir /path/to/triplepstack` or install via your plugin marketplace (`.claude-plugin/plugin.json` + `hooks/hooks.json`, passes `claude plugin validate --strict`).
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

For optional cross-provider code reviews, install and sign in to `claude` or `codex`. For pull requests, install `gh` or `glab`. Run `flow doctor` to verify your local environment.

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
| `flow worktree create\|merge\|clean\|list` | Manages isolated git worktrees under `.flow/worktrees/` for parallel tasks or visual before/after checks |
| `flow compound [--write docs/solutions/...]` | Distills settled invariants, security mitigations, and review lessons into a secret-scrubbed Markdown note for repo memory |
| `triplepstack-greenfield` | Interviews you, maps flows, writes stories, exports issues |
| `triplepstack-migration` | Audits an old codebase, quotes every rule/bug, writes specs, exports issues |

Sequential work stays in a single session (avoiding unnecessary 3×–15× multi-agent token burn); subagents are reserved for fresh read-only **Review** (`triplepstack-reviewer`) and **Audit** (`triplepstack-auditor`), broad multi-file **Explore** (`triplepstack-explorer`), and worktree-isolated disjoint `parallel` **Implement** tasks (`triplepstack-worker`). `flow prompt review|audit` writes the exact prompt a CLI reviewer would get (dedicated review or audit guide, goal/criteria, proof summary for audits, schema, and the filtered diff from the base), and `flow record-review` stores the subagent's reply. Cross-provider reviews (`flow review claude|codex`) run inside clean `git checkout-index` snapshots (no `.git` pointer, no `.env`/key files while keeping `.env.example`, immune to `.gitattributes` `export-ignore`, and no repo agent instruction files) whenever configured or installed.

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

Run unit tests (186 tests across 9 suites), release consistency checks, and polyglot eval dry-runs (5 multi-file repos + 10 smoke fixtures + 29 trigger cases):

```sh
python3 tools/release.py check
python3 tests/run.py
python3 evals/run_eval.py --dry-run
```

Run live reviewer smoke checks, distractor-hardened trigger evals, and paired baseline vs. `triplepstack-flow` A/B benchmarks on realistic multi-file Python & TypeScript 7 repos (see [`evals/README.md`](evals/README.md) and [`evals/BENCHMARK.md`](evals/BENCHMARK.md)):

```sh
python3 evals/run_eval.py --live-review claude
python3 evals/run_eval.py --trigger-eval --provider claude --model sonnet --out evals/results-triggers.json
python3 evals/run_eval.py --provider claude --suite repos --flow-mode full --model sonnet --task all --out evals/results-ab.json
```

**Recorded live results (`claude` 2.1.356 / `sonnet`, 2026-12-23):**
- `claude plugin validate --strict`: **PASS** (0 errors, 0 warnings; 3 skills, 4 subagents, 1 `PreToolUse` hook).
- `--live-review claude`: **PASS** (12.6s, 4/4 real findings including Python `<3.11` stack advice).
- `--trigger-eval` (29 prompts + 6 competing distractors): **29/29 (100% accuracy, 0% negative FPR, 1.00 F1 across all 3 skills)**.
- `--suite repos --flow-mode full` (5 multi-file Python & TypeScript 7 repos): **5/5 hidden verify pass, 5/5 `tsc`/repo tests pass, 5/5 `flow check proof` READY, 0% weakened tests**, and isolated subagent reviews caught real out-of-spec security/DoS bugs missed by baseline (`NaN` lease expiry DoS, mutable share-link un-revocation, viewer→owner escalation, TOCTOU DNS-rebinding escalation) at ~4.1× baseline token/cost (see [`evals/BENCHMARK.md`](evals/BENCHMARK.md)).

## Not tested live yet

- Live Codex CLI trajectories, multi-trial (`--trials 3`) variance runs, opening real PRs, and creating real Jira/Linear tickets.
- Dart and Flutter advice is derived from official docs and source code without running Dart/Flutter toolchains in CI.

## Thanks

Ideas were inspired in part by [Matt Pocock's skills](https://github.com/mattpocock/skills), [Addy Osmani's agent-skills](https://github.com/addyosmani/agent-skills), [Jesse Vincent's superpowers](https://github.com/obra/superpowers), and Lauren Tan's pstack. This is an independent project.

## License

[MIT](LICENSE)
