# Changelog

All changes that matter to someone who uses these skills. Versions follow [Semantic Versioning](https://semver.org). What that means for a skill is in the [README](README.md#versions).

## [Unreleased]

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

[Unreleased]: https://github.com/tripleP16/triplepstack/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/tripleP16/triplepstack/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/tripleP16/triplepstack/releases/tag/v0.1.0
