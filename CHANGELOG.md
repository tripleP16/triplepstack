# Changelog

All changes that matter to someone who uses these skills. Versions follow [Semantic Versioning](https://semver.org). What that means for a skill is in the [README](README.md#versions).

## [Unreleased]

### Changed (Breaking)

- Simplified installation strictly to `npx skills add tripleP16/triplepstack` and removed native plugin manifests (`plugin.json`, `hooks.json`, `.claude-plugin/`), shell installers (`install.sh`, `scripts/install.sh`), and standalone `hooks/guard.py`.

### Added

- Dedicated `references/audit-guide.md` and automatic `.flow/proof.json` run summaries in `--mode audit` prompts so Audit checks goal completion and real proof rather than duplicating Review.
- Round-2+ review prompts include previously rejected findings (as untrusted context to verify) to reduce review oscillation.
- `flow doctor` (runtime, git, settings, and optional CLI check), `flow status` (session resumption with current stage, completed gates, open findings, and next stage file), and `flow summary` (session telemetry).
- Context-scoped Q4 2026 subagents in `agents/`: read-only `triplepstack-reviewer` & `triplepstack-auditor` (`omitClaudeMd: true`, `effort: high`, `maxTurns: 15`), fast read-only `triplepstack-explorer` (`model: haiku`, `effort: low`, `maxTurns: 12`), and worktree-isolated `triplepstack-worker` (`isolation: worktree`, `effort: medium`, `maxTurns: 25`), with single-agent-first orchestration and zero persona/praise slop.
- Four new version-aware stack flavors with 24 advisory checks (78 total across 11 stacks): **React** (`19.3.1`), **Next.js** (`16.5.2`), **Go** (`1.26`, detected from `go.mod`), and **FastAPI** (`0.168.4`).
- Immutable `.flow/baseline.json` written by `flow start` to prevent silent downgrades of `kind`, `checks`, `risk`, `size`, `stages`, `base`, or `tickets` in `brief.json`.
- AAIF `agentskills.io` `license: MIT` and `compatibility:` frontmatter on all three `SKILL.md` files and `<untrusted_goal>`/`<untrusted_diff>` XML delimiters in review/audit prompts.
- Modularized `skills/triplepstack-flow/scripts/flow.py` into focused stdlib modules (`git_ops.py`, `tickets.py`, `review.py`, `gates.py`, `flow.py`).
- Parallelized `tests/run.py`, added `ruff` lint and `--dry-run` evals to CI, expanded `evals/tasks/` to 8 multi-file/security/concurrency tasks, and added `--flow-mode full` to `evals/run_eval.py`.

### Fixed

- `review_prompt()` now excludes lockfiles and generated `NOISE_FILE` diffs (summarizing them as stats) so dependency updates do not trip `MAX_DIFF`.
- `export_snapshot()` strips repo-level agent instruction/config files (`.codex/`, `.claude/`, `.agents/`, `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`) from external reviewer snapshots.
- `validate_findings()` rejects `line < 1` and empty file paths, and `store_review()` warns when a finding cites a nonexistent file.
- `gate_plan()` rejects missing/duplicate task IDs and circular `depends_on` graphs.
- `gate_proof()` requires `exit == 0`, rejects shell-chained no-op commands (`|| true`, `; true`, `python3 -c 'pass'`, `node -e ""`), verifies `target` on `perf-before`/`perf-after` runs, and rejects mutation runs recorded before the current code's first passing test even when no earlier test ran.
- `gate_fix()` rejects findings marked `fixed` before any code changed (`marked_tree == item["tree"]`), and `gate_pr()` flags post-review edits when `audit` is omitted.
- `weakened_tests()` no longer treats any bare `for ... in` loop as a parameterized test refactor, and recognizes Go and Rust assertions.
- `issues.py` parses `acli jira workitem create --json` as JSON before regex fallback (avoiding capturing keys mentioned in descriptions) and cleans up `issue.txt` in `finally`.
- `stack.py` strips inline trailing `#` and `//` comments outside string literals while keeping URLs inside strings intact.

### Fixed

- A run from a ticket starts once. The skill used to run `flow start` inside the ticket stage and again in Start, and the second one moved `.flow/ticket.md` and the criteria into `.flow/old/`, so the ticket check failed later. The ticket stage now has a Read part before `flow start` and a Record part after it, and `flow start` says when it set aside a ticket copy.
- The fresh-subagent review and audit see the whole change. The stage files asked for "the current git diff", which is empty once the work is committed and misses new files. `flow prompt review|audit` now writes the same prompt `flow review` sends, with the reply schema and the fenced diff from the base.
- The refine stage ends with `flow check refine`, and keeps the `from` link from each `done_when` item to its ticket criterion.
- Explore allows the one edit it asks for: a new failing test that reproduces a bug.
- The skill no longer says to always stop at the plan, which the `stops` setting can turn off.
- The guard hook catches more ways to write `.flow/proof.json` or `.flow/findings.json`: paths such as `.flow/./proof.json` or `sub/../.flow/proof.json`, quoted paths, `truncate`, `dd of=`, `sponge`, `ln`, Python `open(..., 'r+')` and Node `writeFileSync`.
- The guard hook asks before `git push`, `gh pr create` and `export --go` also when the command starts with spaces, sits on a later line, has a `FOO=1` prefix or an `env` or `command` wrapper, runs in `( )`, uses a quoted `-C 'my repo'`, or runs Python with `-B`. A hook input that is not a JSON object no longer crashes it.
- `flow spots` finds `@ts-ignore`, `@ts-nocheck` and Dart `// ignore:` on a line of their own. Before, every line that starts with a comment was skipped, so these never fired.
- A string such as `"src/*"` no longer hides the code after it from `flow spots` until a later `*/`.
- A broken `node_modules/<package>/package.json` no longer stops `flow stack`. It falls back to the lockfile.
- Running the tests again after undoing the deliberate break no longer makes `flow check proof` call the break out of date.
- With `max_rounds` above 2, a `blocker` or `hard` finding from a later review round needs a review after that round. Before, an earlier round counted.
- `/usr/bin/true` and `/bin/true` count as no-op checks, like `true`.
- `flow run` with unbalanced quotes, and `flow record-review --file` or `flow review --flavor` with a missing file, stop with a message instead of a traceback.
- The `.flow` files are written as UTF-8 and replaced in one step, so a goal or ticket with accents works under a non-UTF-8 locale, such as on Windows.
- `mig check` no longer accepts a path in `files` that points outside the old project, such as `../secret.txt`.
- `green` says when `map.json` does not have the shape of `map.md`, and both exports say when `export.json` is not valid JSON, instead of a traceback.
- The A/B eval records `tests_weakened`, which its README promised, and counts new files in `changed_lines`.
- The live eval workflow fails when the eval fails. GitHub's default shell has no `pipefail`, so `| tee` hid the exit code.
- The installer leaves out `__pycache__` and `.DS_Store`.
- `tools/release.py check` also checks that both `hooks.json` files are valid JSON, that `hooks/guard.py` is there, and that the README's check counts per stack match the rule files.

### Added

- The Jira and Linear setup lines say how to connect in Antigravity.

### Changed

- Skill descriptions name the cases each skill handles. `triplepstack-flow` no longer says "non-trivial", since it has a small mode.
- Greenfield and migration save each answer as it comes, so a stopped interview can go on from the map.
- The migration explore subagent gets the old project's path and its flow's entries. Caveat, bug and security are defined where findings get their kind.
- Limits in the stage files name their setting (`small_lines`, `max_parallel`, `max_rounds`) instead of repeating its default as a rule.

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
