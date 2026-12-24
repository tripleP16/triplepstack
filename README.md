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
| `agents/triplepstack-reviewer.md` | Read-only subagent (read and search tools only: Claude's `Read`/`Grep`/`Glob` and Antigravity's `view_file`/`grep_search`/`find_by_name`/`list_dir`/`read_file`; `omitClaudeMd: true`, `effort: high`, `maxTurns: 15`) for Stage 6 isolated review |
| `agents/triplepstack-auditor.md` | Read-only subagent (read and search tools only: Claude's `Read`/`Grep`/`Glob` and Antigravity's `view_file`/`grep_search`/`find_by_name`/`list_dir`/`read_file`; `omitClaudeMd: true`, `effort: high`, `maxTurns: 15`) for Stage 8 goal & proof audit |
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
# where npx put the skills: .agents/skills in this project, or ~/.agents/skills with -g
FLOW=$(ls -d .agents/skills/triplepstack-flow ~/.agents/skills/triplepstack-flow 2>/dev/null | head -1)/scripts/flow.py
python3 "$FLOW" install-agents --target all --dry-run
python3 "$FLOW" install-agents --target all
python3 "$FLOW" install-hooks --target all --dry-run
python3 "$FLOW" install-hooks --target all
```

Use the same `--target` for both, so each harness that gets the guard gets the subagents too.

Pass `--scope user` to install globally, `--target claude|antigravity|codex|all`, or `--uninstall` to remove cleanly.

### Option 3: A checked release archive

Each GitHub release carries `triplepstack.skill` (a zip of the plugin: skills, subagents, hooks and manifests), its CycloneDX bill of materials `triplepstack.cdx.json`, `SHA256SUMS`, and a signed build provenance attestation for all three. To install a release you have checked:

```sh
gh release download v0.3.0 --repo tripleP16/triplepstack
shasum -a 256 -c SHA256SUMS      # sha256sum -c SHA256SUMS on Linux
gh attestation verify triplepstack.skill --repo tripleP16/triplepstack
unzip -q triplepstack.skill -d triplepstack
```

Then load the folder as a native plugin (Option 1): `claude --plugin-dir ./triplepstack`, or place it where Antigravity reads plugins. To rebuild the zip yourself, run `python3 tools/release.py package` on the tagged commit and compare it with `SHA256SUMS`.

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
| `flow verify [--clean-copy] [--json FILE]` | Reruns the locked checks on the committed code and trusts no file flow wrote; works in CI from the `commands` setting, with ready workflows in `skills/triplepstack-flow/assets/ci/` for GitHub Actions, GitLab CI, Azure Pipelines and Bitbucket Pipelines |
| `flow pr-feedback [--pr N]` | After the PR is open: adds its unresolved review threads (every page, with their replies) and failing CI checks (GitHub, GitLab) to the findings, so the fix gate settles them before the next push |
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
| `review`, `audit` | `[]` (fresh subagent) | Reviewer CLIs flow may send the diff to without asking: `claude`, `codex`, `agy`. `flow review all` uses only these and refuses when the list is empty; the guard asks before `flow review <cli>` sends code to a CLI not listed here |
| `host` | detected from the remote | `github`, `gitlab`, `bitbucket` or `azure`: picks the guide for opening the PR |
| `tracker` | asks | `linear`, `jira`, `github`, `gitlab` or `azure` for bare keys like `ENG-123` |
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

Run the unit tests (10 suites; `tests/run.py` prints the count), release consistency checks, and the eval dry run (40 routing cases, both held-out sets and 45 gate attacks):

```sh
python3 tools/release.py check
python3 tests/run.py
python3 evals/run_eval.py --dry-run
```

Run the live reviewer smoke test, routing evals against 12 look-alike distractor skills, real skill activation in headless Claude Code, and the scripted gate attacks (see [`evals/README.md`](evals/README.md)). The repository keeps no recorded benchmark results; each run writes its report where `--out` points.

```sh
python3 evals/run_eval.py --live-review claude
python3 evals/run_eval.py --trigger-eval --provider claude --model sonnet --out results-triggers.json
python3 evals/run_eval.py --activation-eval --cases heldout2 --tools full --model sonnet --trials 3 --out results-activation.json
python3 evals/run_eval.py --gate-attacks   # no API calls; also part of --dry-run
```

`claude plugin validate --strict --profile directory .` passes with nothing to report (3 skills, 4 subagents, 1 `PreToolUse` hook, icon, declared network hosts), and so does the marketplace manifest. CI runs the same command.

## Not tested live yet

- Codex CLI evals: the harness supports Codex for routing and review, but they have not been run.
- Opening real PRs, `flow pr-feedback` against a real PR, and creating real Jira, Linear, GitLab or Azure Boards issues.
- The Bitbucket and Azure DevOps guides and the GitLab and Azure Boards exports are tested against stand-ins for their tools, not real servers.
- `flow perf`, `flow review all` and the worker `--branch` merge are tested in the suite with stand-in reviewers and benchmarks, not on a real project.
- The Rust, Java/Kotlin, .NET, Rails, SQL migration, Docker, Terraform and Kubernetes advice is unit-tested against examples, not against real projects.
- Dart and Flutter advice is derived from official docs and source code without running Dart/Flutter toolchains in CI.

## Thanks

Ideas were inspired in part by [Matt Pocock's skills](https://github.com/mattpocock/skills), [Addy Osmani's agent-skills](https://github.com/addyosmani/agent-skills), [Jesse Vincent's superpowers](https://github.com/obra/superpowers), and Lauren Tan's pstack. This is an independent project.

## License

[MIT](LICENSE)
