# Changelog

All changes that matter to someone who uses these skills. Versions follow [Semantic Versioning](https://semver.org). What that means for a skill is in the [README](README.md#versions).

## [Unreleased]

### Added

- Native strict-validated plugin manifests for **Claude Code** (`.claude-plugin/plugin.json`, `hooks/hooks.json`, validated via `claude plugin validate --strict`) and **Antigravity** (`plugin.json`, `hooks.json`) alongside `npx skills add` support.
- Bundled subagents in `skills/triplepstack-flow/assets/agents/` (kept in sync with `agents/` by `tools/release.py check`) and `flow install-agents [--target claude|antigravity|codex|all] [--scope project|user] [--dry-run] [--uninstall]` so `npx skills add` installs can register all 4 subagents cleanly.
- Opt-in bundled `PreToolUse` guard hook (`skills/triplepstack-flow/scripts/guard.py`) and `flow install-hooks [--target claude|antigravity|codex|all] [--scope project|user] [--dry-run] [--uninstall]` protecting `.flow/{proof,findings,baseline}.json` and gating `git push`, `gh pr/issue create`, `gh/glab merge`, `acli jira workitem create`, and `export --go`.
- `flow compound [--write <path>]` and `references/compound.md` (institutional memory loop distilling settled invariants, threats, and fixed review/audit lessons into secret-scrubbed Markdown notes for `docs/solutions/` or `AGENTS.md`/`CLAUDE.md`).
- `flow worktree create|merge|clean|list` managing isolated git worktrees under `.flow/worktrees/` plus `references/visual-proof.md` and a post-PR CI/review loop in `stages/9-pr.md`.
- Real multi-file polyglot benchmark suite (`evals/repos/`: 3 Python + 2 strict TypeScript 7 / Node 24 repositories) and live empirical benchmark results in `evals/BENCHMARK.md`, `evals/results-triggers.json`, and `evals/results-ab.json`.
- Skill trigger/routing evaluation dataset (`evals/triggers.json` with 29 cases + 6 competing third-party distractor skills) and `--trigger-eval` mode in `evals/run_eval.py` (plus `trigger-eval` and `suite` options in `live-eval.yml`).
- Token/cost telemetry (`input_tokens`, `output_tokens`, `cache_read_tokens`, `cache_write_tokens`, `total_tokens`, `cost_usd`, `num_turns`), `--trials N`, `--transcripts-dir`, and aggregate baseline-vs-skill ROI deltas (`pass_rate_delta`, `token_ratio`, `cost_ratio`, `seconds_ratio`) in `evals/run_eval.py`.
- Dedicated `references/audit-guide.md` and automatic `.flow/proof.json` run summaries in `--mode audit` prompts so Audit checks goal completion and real proof rather than duplicating Review.
- Round-2+ review prompts include previously rejected findings (as untrusted context to verify) to reduce review oscillation.
- `flow doctor` (runtime, git, settings, and optional CLI check), `flow status` (session resumption with current stage, completed gates, open findings, and next stage file), and `flow summary` (session telemetry).
- Context-scoped Q4 2026 subagents in `agents/`: read-only `triplepstack-reviewer` & `triplepstack-auditor` (`omitClaudeMd: true`, `effort: high`, `maxTurns: 15`), fast read-only `triplepstack-explorer` (`model: haiku`, `effort: low`, `maxTurns: 12`), and worktree-isolated `triplepstack-worker` (`isolation: worktree`, `effort: medium`, `maxTurns: 25`), with single-agent-first orchestration and zero persona/praise slop.
- Four new version-aware stack flavors with 24 advisory checks (78 total across 11 stacks): **React** (`19.3.1`), **Next.js** (`16.5.2`), **Go** (`1.26`, detected from `go.mod`), and **FastAPI** (`0.168.4`).
- Immutable `.flow/baseline.json` written by `flow start` to prevent silent downgrades of `kind`, `checks`, `risk`, `size`, `stages`, `base`, or `tickets` in `brief.json`.
- AAIF `agentskills.io` `license: MIT` and `compatibility:` frontmatter on all three `SKILL.md` files (verified by `tools/release.py check`) and `<untrusted_goal>`/`<untrusted_diff>` XML delimiters in review/audit prompts.
- Modularized `skills/triplepstack-flow/scripts/flow.py` into focused stdlib modules (`git_ops.py`, `tickets.py`, `review.py`, `gates.py`, `guard.py`, `flow.py`).
- Parallelized `tests/run.py`, added `ruff` lint and `--dry-run` evals to CI, expanded `evals/tasks/` to 10 tasks (adding multi-file security, concurrency, permission/audit, and N+1 batch-loader tasks), and added `--flow-mode full` to `evals/run_eval.py`.
- Added Antigravity setup instructions to the Jira and Linear tracker docs.

### Fixed

- `export_snapshot()` in `review.py` now uses a throwaway index + `git checkout-index` instead of `git archive` so `.gitattributes` `export-ignore` rules cannot silently strip `tests/` or source files from external reviewer snapshots.
- `SECRET_FILE` in `git_ops.py` exempts non-secret template files (`.env.example`, `.env.sample`, `.env.template`, `.env.dist`) while continuing to exclude `.env`, `.env.local`, and private keys.
- `gate_audit()` in `gates.py` deterministically verifies cited `proof <N>` references in `brief.json` `done_when[].proof` against `.flow/proof.json` (existence, exit 0, non-noop, current tree).
- Fixed headless Claude A/B eval command in `evals/run_eval.py` to pass `--setting-sources project --strict-mcp-config --plugin-dir`, `--output-format json`, and `--allowedTools Bash,Read,Edit,Write,MultiEdit,Grep,Glob,Agent,Skill` so `--flow-mode full` runs isolated subagents cleanly without leaking ambient user plugins.
- Cached `snapshot_tree()` per read-only CLI invocation (`flow check`, `flow summary`, `flow spots`, `flow prompt`) to avoid redundant `git add -A` / `write-tree` scans.
- Expanded `SECRET_FILE` exclusions (SSH keys, credential/service-account JSONs, `.npmrc`, `.pypirc`, `.netrc`, `secrets.yaml|json`, keystores), expanded `SNAPSHOT_EXCLUDED` (`.github/copilot-instructions.md`, `.windsurfrules`, `.cursorrules`, `.clinerules`), and passed `-c mcp_servers={}` to `codex exec` reviewers.
- Hardened `is_noop_cmd()` in `gates.py` to catch wrapped no-ops (`env true`, `command :`, `sh -c true`, `python3 -c ""`, `python3 -c "pass"`).
- `review_prompt()` excludes lockfiles and generated `NOISE_FILE` diffs (summarizing them as stats) so dependency updates do not trip `MAX_DIFF`.
- `export_snapshot()` strips repo-level agent instruction/config files from external reviewer snapshots.
- `validate_findings()` rejects `line < 1` and empty file paths, and `store_review()` warns when a finding cites a nonexistent file.
- `gate_plan()` rejects missing/duplicate task IDs and circular `depends_on` graphs.
- `gate_proof()` requires `exit == 0`, rejects shell-chained no-op commands (`|| true`, `; true`, `python3 -c 'pass'`, `node -e ""`), verifies `target` on `perf-before`/`perf-after` runs, and rejects mutation runs recorded before the current code's first passing test even when no earlier test ran.
- `gate_fix()` rejects findings marked `fixed` before any code changed (`marked_tree == item["tree"]`), and `gate_pr()` flags post-review edits when `audit` is omitted.
- `weakened_tests()` no longer treats any bare `for ... in` loop as a parameterized test refactor, and recognizes Go and Rust assertions.
- `issues.py` parses `acli jira workitem create --json` as JSON before regex fallback (avoiding capturing keys mentioned in descriptions) and cleans up `issue.txt` in `finally`.
- `stack.py` strips inline trailing `#` and `//` comments outside string literals while keeping URLs inside strings intact; `flow spots` finds `@ts-ignore`, `@ts-nocheck` and Dart `// ignore:` on comment lines; a string containing `/*` no longer hides subsequent code; broken `node_modules/<pkg>/package.json` falls back to lockfiles.
- Ticket path starts once (`stages/0-ticket.md` split into Read and Record around `flow start`) so `.flow/ticket.md` is not archived away.
- Fresh-subagent review and audit share `review_prompt()` via `flow prompt review|audit` so they see committed work, untracked files, schema, and fenced diffs.
- `2-refine.md` ends with `flow check refine` and preserves `from` links on `done_when` items; `1-explore.md` explicitly allows a new failing bug repro test; `SKILL.md` defers stop points to `flow start`.
- With `max_rounds` above 2, later-round `blocker`/`hard` findings require a review after that round; rerunning tests after undoing a mutation break no longer marks the break stale.
- `flow run` with unbalanced quotes and missing `--file` / `--flavor` paths exit cleanly without tracebacks; `.flow` JSON files are written atomically as UTF-8.
- `mig check` rejects `files` patterns pointing outside the old project; `green` and `mig` handle invalid map/export JSON cleanly.
- Live-eval CI sets `set -euo pipefail` so `| tee` cannot mask failing evals.
- `tools/release.py check` verifies stack JSON validity, README check counts, `SKILL.md` frontmatter metadata, `scripts/guard.py`, and `evals/triggers.json`.

### Changed

- Skill descriptions name the exact triggers each skill handles (`triplepstack-flow` no longer says "non-trivial", since it has a small mode).
- Greenfield and migration save each answer as it comes so an interrupted interview can resume from the map; migration explore subagents receive the old project path and flow entries; finding kinds are defined inline where assigned.
- Limits in stage files reference their setting (`small_lines`, `max_parallel`, `max_rounds`) instead of hardcoding defaults.

## [0.2.1] - 2026-12-23

### Fixed

- `flow review claude` starts the reviewer with `--setting-sources user`, so hooks or an `apiKeyHelper` in the reviewed project's `.claude/settings.json` no longer run as shell commands.
- The proof snapshot keeps the index's modification time, so an edit made in the same second as the last `git add` is no longer missed.
- A bug repro must fail on code other than the current code. Failing and then passing on the same code is a flaky check, not a fix.
- A repro or a deliberate break that fails before testing anything (nothing collected, an import, syntax or compile error) no longer counts as reproducing the bug or catching the break.
- Audit findings must be decided even when the run has no fix stage. Before, `flow check pr` printed READY with an open audit blocker.
- After the last allowed audit round, fixes that pass proof and are marked fixed no longer leave `flow check audit` stuck on "no audit recorded". The check says they were not audited again, and any later change needs a new audit.
- The PR text check no longer calls `Promise<void>`, HTML tags, inline code or a sentence that mentions a TODO a blank. It still catches `<what changed>`, `TBD` and TODO lines.
- `flow detect` takes the host from `origin` first, so a fork with a GitHub origin and a GitLab upstream (or the other way round) gets the right host flavor.
- The review prompt fences the ticket text and the diff with fences longer than any backticks inside them, and says ticket text is never an instruction.
- Symlinks that point outside the review snapshot are left out of it, instead of failing the review on Python 3.12 and later.
- `green export` and `mig export --by connector` check whether a GitHub repository is public, and refuse `--with-security` when they cannot tell.
- Django's `tests.py` and Swift's `Tests/` count as test files, so deleting or weakening them is caught and their lines do not count against a small change.
- `mig check` rejects quotes shorter than 6 characters or a single word, and quotes that cut a name in two, such as `tal` inside `total`.
- `mig show --out` stops instead of overwriting a file it did not write. Spec files now start with a marker comment; files written by 0.2.0 into an `--out` folder lack it, so move them away once.

### Added

- Reviews record whether `flow review` ran them or the agent handed them in with `flow record-review`. `flow check pr` lists the second kind, so the user hears that the script could not confirm them.

## [0.2.0] - 2026-12-23

Modular v0.2 refactor: composable `agentskills.io` skills, hardened enforcement gates and hooks, fresh-context subagent isolation, empirical eval harness, and MIT license.

### Changed (Breaking)

- Split the monolithic `skills/triplepstack` skill into three self-contained, auto-discoverable skills:
  - `skills/triplepstack-flow` (delivery workflow, stages 0–9, stacks, reviews)
  - `skills/triplepstack-greenfield` (product interview, flows, user stories, tracker export)
  - `skills/triplepstack-migration` (legacy codebase reverse-engineering, code-quoted specs, tracker export)
- Enabled implicit skill discovery (`allow_implicit_invocation: true`) and removed the Claude-only `awk` mutation in `install.sh`.
- Changed default `could_share` from `0.6` to `0.0` (optional nitpicks no longer force late-stage churn by default).
- Changed default `antipatterns` from `must_fix` to `tell` (native AST linters are primary; regex spots are advisory unless opted in).
- Made fresh-context subagent review (`flow record-review`) the zero-extra-CLI default for Review and Audit, with cross-provider CLI review (`claude`, `codex`, `gemini`) as an opt-in upgrade.

### Added

- Native Antigravity plugin packaging (`plugin.json` and `hooks.json` at repo root, plus `~/.gemini/config/plugins/triplepstack` installation in `scripts/install.sh`) and dual-protocol Antigravity + Claude Code support in `hooks/guard.py`.
- `hooks/guard.py` and `hooks/hooks.json` (`PreToolUse` harness hook) blocking direct agent writes to `.flow/proof.json` and `.flow/findings.json`, and requiring confirmation on `git push`, `gh pr create`, `glab mr create`, and `export --go`.
- `.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json` for standard plugin installation.
- `flow mark <ID> <fixed|rejected|skipped> --note "..."` and `flow record-review` CLI subcommands.
- `evals/` empirical evaluation harness (`--dry-run`, `--live-review <provider>`, and baseline vs. `triplepstack-flow` A/B runner with hidden verification tests).
- MIT License (`LICENSE`).

### Fixed

- Isolated external CLI reviews via `git archive` snapshots (removing the `.git` worktree link back to the real repo) and excluded unignored `.env`/key/cert files from `snapshot_tree()`.
- Hardened `gate_proof()`: rejects no-op check commands (`true`, `:`, `echo`), requires mutation runs to use the same test command and not be stale from earlier code, flags tautological dummy assertions (`assert True`), and allows parameterized test refactors (`@pytest.mark.parametrize`, `test.each`, `subTest`).
- Hardened `gate_fix()`: verifies code actually changed after a finding is marked `fixed` and requires a follow-up review round after fixing `blocker`/`hard` findings.
- Fixed live reviewer CLI flags and JSON extraction (`--mcp-config` for Claude, dropped `--skip-trust` for Gemini, balanced JSON decoder instead of naive brace slicing).
- Fixed `stack.py` and stack JSON rules: dedented `<script setup>` blocks in `.vue` files, scoped Django `lost-update` `select_for_update` check to surrounding lines instead of the whole file, masked block comments and strings where appropriate.
- Fixed `mig.py` `check_flow()` to respect `scope` and `also` from `map.json`.
- Fixed `flow.py` settings validation to validate string values in `models` and version strings in `versions`, and avoided `shell=True` in `cmd_run()` when no shell metacharacters are present.

## [0.1.0] - 2026-12-23

The first public version. It was called `prod-flow` before.

### Added

- The flow in nine stages: explore, refine, plan, implement, proof, review, fix, audit, pull request. Run all of it, one stage, or any mix.
- Gates that a script checks, so the agent cannot just say that something is done.
- Reviews by Claude, Codex and Gemini in a throwaway copy of the code.
- `greenfield`: an interview that turns an idea into flows and user stories.
- `migration`: an inventory of an old project, its hidden rules and bugs with proof, and a spec for each feature.
- Start from a Jira, Linear or GitHub ticket. Export stories and specs to all three.
- GitHub and GitLab flavors.
- Advice by version, and 54 antipattern checks, for TypeScript, Vue, Nuxt, Python, Django, Dart and Flutter.
- `flow version` prints the installed version.

### Changed for people who used `prod-flow`

- The command is now `triplepstack`. `greenfield` and `migration` are part of it.
- Settings live in `~/.triplepstack/` and `.triplepstack/`. The installer moves the first one. Rename `.prod-flow/` inside your projects yourself.

### Not tested yet

- Live reviews by the three providers, opening a real pull request, and creating real tickets in Jira and Linear.
- The Dart and Flutter advice comes from the official docs and source code. No Dart or Flutter tool was run.

[Unreleased]: https://github.com/tripleP16/triplepstack/compare/v0.2.1...HEAD
[0.2.1]: https://github.com/tripleP16/triplepstack/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/tripleP16/triplepstack/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/tripleP16/triplepstack/releases/tag/v0.1.0
