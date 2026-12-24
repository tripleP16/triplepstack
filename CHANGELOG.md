# Changelog

All changes that matter to someone who uses these skills. Versions follow [Semantic Versioning](https://semver.org). What that means for a skill is in the [README](README.md#versions).

## [Unreleased]

### Security

- Words after the locked test command can only pick tests (`-k`, `-p *.py`, a test path in the project, `-v`), never add a runner flag, a shell operator or a path outside the project. Recorded runs drop variables that inject code into runners (`PYTEST_ADDOPTS`, `JDK_JAVA_OPTIONS`, `GIT_CONFIG_*`, `DOTNET_STARTUP_HOOKS` and others) and temporary or relative `PATH` folders.
- A locked check cannot run a script outside the project (`python3 /tmp/fake.py`) or a program from a temporary folder.
- The whole review prompt is redacted before a reviewer CLI sees it, not only the diff: the goal, the commands run, earlier notes and the project's own notes too. More token shapes are caught (AWS temporary keys, webhook secrets, Linear, Atlassian, npm and PyPI tokens).
- The guard sees `awk -i inplace`, `git -C <dir> checkout`, `git apply` or `git am` of a patch that names flow state, archive extraction into `.flow`, an attached `gh api -XPOST`, options before `acli jira`, writes through nested parentheses in `open()`, the signing key named in pieces, and writes inside subshells. Tracker MCP tools are judged by their first verb after a product word (`jira_get_issue` reads, `check_and_merge_pr` writes).
- Antigravity's `run_workflow` tool, which runs Python, is registered with the guard and judged like inline code.
- Replacing an agent instruction file (a whole new `AGENTS.md`, `CLAUDE.md` or `GEMINI.md` by a file tool, or a shell write into one) asks first, as the guard's own description already said; small edits to one do not.
- The reviewer's snapshot has secret-shaped text redacted in its files too, not only in its prompt; Hugging Face tokens are caught.
- Read-only subagents installed for Antigravity also refuse `run_workflow`, `invoke_subagent` and `browser_subagent`, so they cannot run code or start an agent that may write.
- `flow start` refuses to leave out a test suite the project's files show: add `--check test`, or pass `--no-tests '<reason>'` with the user's yes, and the PR text must quote that reason.
- Locked checks, benchmarks and migration runs cannot use a path outside the project (`../fake.py`, a test folder in `/tmp`, a script not written yet) or one in `.flow` or `.git`. `flow verify` holds settings commands to the same rules as `flow start`. `--version`, `--help` and `git status`-style commands count as trivial.
- The guard sees `git -c alias.*` (judging what the alias runs) and `git -c` settings that run programs (`core.hooksPath`, `core.fsmonitor`, `core.sshCommand` and others); `python3 -m timeit`, `cProfile`, `profile`, `trace` and `pdb`; `xargs` fed protected paths; `env -S`; for-loop word lists; `git apply` and `patch` fed on stdin; archives on disk that hold `.flow` state; `curl -o` and `wget -O` into state; reads of the key from inside its folder, by `find -name key -exec`, or through `tar -C .git`; `run_workflow` pointed at a script file; copies, `tee` and `sed -i` into agent instruction files; curl's `--url=`; and `glab api --input`.
- A reviewer CLI that is a `#!` script outside the folders package managers install into counts as a possible stand-in at any size, and so does a real one whose base URL or proxy points at this machine or whose settings folder is in a temporary folder or the project. Antigravity reviews get only Gemini and Vertex sign-in variables, not gcloud's SDK settings or other Google tokens.
- The repro journal lives in git's private folder, not `.flow/restore`; one left in the old place is still restored.
- CI templates refuse a `TRIPLEPSTACK_REF` that is not a full 40-character commit and check the checkout matches it.
- `flow verify --settings-from <ref>` takes the checks from `.triplepstack/settings.json` at another commit, and both CI templates use the base branch's, so a pull request cannot weaken the checks it is judged by.
- Test-picking options cannot point outside the project either (`-p ../x.py`, unittest's `-t /tmp`).
- `TRIPLEPSTACK_ALLOW_REMOTE=1` covers plain pushes, PR, MR and issue changes and tracker exports only. Force pushes, branch deletes, publishing, deploys, infrastructure changes, raw API writes, repository deletes and `flow start --restart` always ask.
- A file too large to redact (over 2 MB) is taken out of the reviewer's snapshot instead of being sent unread. The migration skill refuses quotes holding any of the token shapes the flow skill redacts.
- Check commands are judged by what they finally run: wrappers and their options (`env -i`, `nice`, `time`, `timeout 300`, `nohup`, `stdbuf`, `xvfb-run`), package runners (`uv run`, `poetry run`, `npx`, `pnpm exec`, `bundle exec`) and redirections are seen through, and `python -m timeit`, `runpy`, `cProfile`, `trace` and `pdb` count as code written inline. In a `&&` chain every step must be a real check or set-up (`cd`, `export`, `source`), and a pipe may only pass the output through `tee`, `cat`, `tail` or `head`, never `sed` or another filter that can rewrite it. The same check covers e2e, migration and benchmark runs and the proof runs the audit cites.
- A check whose program sits outside the project and outside the folders programs are installed into (`../fake.sh`, `~/.cache/fake.sh`) is refused, and so is a script in a folder git ignores (`dist/fake.py`): no review would see it.
- `flow review all` with no CLI under `review` (or `audit`) in the settings refuses instead of sending the code to every reviewer CLI it finds. The guard asks before `flow review <cli>` sends code to a CLI that neither the project's nor the user's settings list.
- The guard reads flow's modules by name in any import form (`import flow`, `from review import`, `importlib.import_module`, `spec_from_file_location`), unless the project has its own module of that name; a `PYTHONPATH` set to flow's scripts; scripts run by path or by `source`; `pushd`; `git config` writes that run programs; `FileIO`, `open()` with a mode held in a variable and Node's write streams; brace and `${X:-...}` expansion; `gh api -fkey=value`; and `run_workflow`'s working folder and scripts with no extension.
- A reviewer's base URL counts as this machine in every spelling (`*.localhost`, `user@127.0.0.1`, `[::ffff:127.0.0.1]`, `2130706433`, `0.0.0.0`, link-local), under any `*_URL`, `*_HOST` or `*_BASE` name (`OPENAI_API_BASE`, `ANTHROPIC_API_URL`), and a `CLAUDE_CONFIG_DIR`, `CODEX_HOME` or `GEMINI_CLI_HOME` other than the CLI's usual folder is named as a possible stand-in.
- `flow check pr` tells the user when the branch commits files named like secrets (`*.pem`, `.env`, `*credentials*.json`), which reviews and `flow verify` leave out.
- The release workflow runs its tests and the npm-installed plugin validation in a job with read-only rights; the job that signs the attestation and creates the release installs nothing, rebuilds the package from the tag and checks it matches the tested build. The release job also runs `ruff format --check`.
- A check command must say what it runs: a command substitution (`$(...)`, backticks), a variable as the program (`X=echo && $X ...`), a runner hook set in the command (`PYTEST_ADDOPTS=...`, `NODE_OPTIONS=...`) or a `PATH`-like variable pointed outside the project (`export PATH=/tmp/fake:$PATH`, `PYTHONPATH=../x`) is refused. `builtin`, `setsid`, `uvx` and `pipx run` are read through like the other wrappers, and the values of `VAR=value` words are checked as paths.
- A flow that chose refine or plan cannot reach a READY PR gate without them: `flow check pr` runs both gates and asks for the scope the user approved. Worktree merges take a task's files only from that approved copy; `--allow-outside` now works with `--branch` too.
- `flow verify --settings-from` inside a flow no longer adds its pass to the signed proof: it ran another commit's checks, not the ones locked at flow start.
- The guard reads scripts run by their full path (`/tmp/forge.py`), code handed to `timeit --setup=`/`-s...` and `pdb -c`, what `python3 -m code` reads, and `ruby -i` edits; strips `ionice`, `gtimeout`, `xvfb-run`, `setsid`, `chronic`, `mise exec`, `asdf exec`, `pipx run` and `pnpm`/`yarn dlx`; follows `${F:0}`-style modifiers, `printf -v`, `read <<<` and arrays; reads `git --config-env <pair>` and asks before `git --exec-path`; and finds the CLI in `flow review --mode audit codex`. A test keeps the guard's wrapper, runner and module tables in step with the proof checks'.
- A reviewer run whose `HOME` or `XDG_CONFIG_HOME` points at a temporary folder or the project, or whose `HOME` is not the account's own, is reported as a possible stand-in, like a redirected base URL.

### Fixed

- Python test edits are read as code: a `return` before the test's first check at any depth (`if True:` then `return`), an `if` on a constant, a broad `except` (also in a tuple, and over several lines) that neither checks nor raises, and assertions that cannot fail (`assertFalse(False)`, `assertTrue(1 == 1)`, `assert "ok"`, `assertEqual(x, x)`) fail the proof gate unless `test_changes` gives the reason.
- Each plan task's files are locked when `flow check plan` passes: adding files or tasks to `plan.json` later widens no worker's scope, `flow check` names what changed, and `flow worktree merge` refuses a name that matches no approved task unless the user agrees to `--allow-outside`.
- A security check runs one scanner for the code and one for the dependencies when both are there (`semgrep ... && osv-scanner ...`), so a SAST config no longer hides a lockfile's audit.
- `flow pr-feedback` reads every page of a pull request's review threads and GitLab discussions, and each thread's replies, not only its first comment.
- Claude reviews get `--max-budget-usd` with their share of what is left of `review_budget_usd`, so one call cannot run past it; a CLI that reports no cost is named, since the budget cannot count it.
- `flow install-hooks --scope project` names a guard inside the project from `$CLAUDE_PROJECT_DIR` for Claude Code, so its hook entry holds no path of this machine. Codex and Antigravity hooks keep the guard's full path, since those tools promise no start folder and a missing script can let tool calls through.
- `tools/release.py new` moves the compare links at the bottom of the changelog to the new version.

- Weakened-test checks catch a swallowed failure written over two lines (`except Exception:` then `pass`, `return` or `_ = ...`; an empty `catch` block or one that only voids the error), any `return` in a test's own body before its first check, and `assertEqual(total([]), total([]))`.
- A `.har` file counts as UI evidence only when it holds recorded requests.
- A test run that found no tests, or whose code did not load (exit 5 on Python 3.12+ and pytest), is named as such.
- `flow status` counts a check as fresh only when the proof gate would: the locked command, passing on this code, and for tests one that shows tests ran with none failing.
- A committed fixture whose name looks like a secret file no longer counts as an uncommitted change.
- A reason that switches a gate off (`migration_check_reason`, `performance.single_run_reason`) must be quoted in the PR text.
- Projects with `uv.lock`, `poetry.lock` or `pdm.lock` run their tests, lint and type checks with `uv run`, `poetry run` or `pdm run`.
- Wrapper scripts that package managers install (Homebrew, volta, asdf, mise, pipx, pyenv, nvm, bun, Nix) are not taken for stand-in reviewer CLIs.
- The release bill of materials carries a package URL and the tool that made it, is checked for the fields CycloneDX 1.6 requires before it is written, and `SHA256SUMS` is attested with the other two files.
- `flow review all` lists one problem once when two reviewers anchor it up to 10 lines apart and quote the same code, not only within 3 lines.
- `flow review all` starts only as many reviewers as `review_budget_usd` has room for, judged by what a review in this flow has cost so far, so one batch run at once cannot overshoot it.
- The README's post-install step finds the skills folder itself and installs agents and hooks for the same harnesses.
- Flutter widgets and screens, SwiftUI views, Jetpack Compose screens and Android layouts count as UI files, so a change to one needs a screenshot, recording or passing e2e run like a web page does.
- Migration explores one or two small flows itself rather than starting subagents; greenfield and migration have anti-rationalization tables like flow's.
- CI and release no longer run the eval dry run a second time: `tests/run.py` already runs it, gate attacks included.
- `flow install-agents` installs for every harness by default, as `flow install-hooks` does, so following the skill's install step never leaves a harness with the guard but no subagents.
- The flow skill routes review comments and failing CI on an open PR (`flow pr-feedback`), and stage 8 says to save screenshots and recordings under `.flow/`, which git ignores, instead of "in the project". Stage 6 names the combined pass's prompt file and how to record it; `flow run --kind` lists `migration`; greenfield and migration list `az` as optional.
- The README says how to download a release, check its checksums and attestation, and install it. The 0.3.0 notes no longer list the benchmark suites that were removed before it shipped.
- `--live-review` can smoke-test `agy` as well as `claude` and `codex`. README and CHANGELOG drift fixed (the `azure` tracker, the subagents' tools, the explorer's model).
- Skipped tests are caught in more spellings: `@pytest.mark.skipif`, `@unittest.skipIf`/`skipUnless`/`expectedFailure`, `pytest.skip()`/`xfail()`/`importorskip()`, `self.skipTest()`, `raise SkipTest`, JUnit `Assume`, PHPUnit `markTestSkipped` and `XCTSkip`. An assertion made always true with `or True` (or always false with `and False`) counts as one that cannot fail, and `if (true) return;` on one line counts as an early return.
- A cited screenshot or archive must be whole: a PNG needs its full signature and a header with a size, a ZIP or Playwright trace must open as an archive, and a PDF must end with `%%EOF`.
- Routing and activation evals fail when they break a limit: `--min-accuracy`, `--max-false-positive-rate` and `--max-parse-errors` (0 by default); the live-eval workflow passes 0.85 and 0.2 unless told otherwise. Reports add pass@k and pass^k over the trials, and count no-skill, distractor and unreadable answers apart.
- The second held-out set has at least six prompts for each skill, plus cross-skill boundary cases (31 in all). The first set's note says it became a development set. `release.py check` checks the routing-case counts the READMEs give, and the eval tests check the gate-attack counts.
- `detect_commands` finds a Swift package (`swift test`, `swift build`, and `swiftlint` when configured). The migration skill's test-file pattern matches flow's (`tests.py`, any case), with a test that keeps them in step.

## [0.3.0] - 2026-12-23

### Added

- **Evals:** ten more gate attacks (45 in all) for the bypasses closed above: a print behind `env -i`, a version check chained to an `echo`, a pipe through `sed`, `python -m timeit`, a `;` after the real tests, a stand-in program outside the project, a script in an ignored folder, `if True: return` in a test, `assertFalse(False)` and `flow review all` with no reviewers. The live reviewer smoke test now fails unless the review reports the seeded missing ownership check in `orders.py` as blocker or hard. `--trigger-eval` honours `--cases heldout|heldout2`, and the live-eval workflow takes the case set and the activation tools as inputs (held-out and full tools by default) and refuses an activation eval with a provider other than Claude.
- CI templates for Azure Pipelines and Bitbucket Pipelines, next to the GitHub Actions and GitLab ones, each rerunning `flow verify` with the target branch's checks.
- **`flow perf --metric '<regex>' -- <benchmark>`** measures the old code (source edits taken out) and the new code several runs each, records the medians and the spread, and the gate calls a gain inside the spread noise. Hand-typed single runs count only with a `single_run_reason` in the brief, and `flow check` tells the user; benchmarks that print, list or are written inline are refused.
- `flow review` records each CLI review's time, and its cost and tokens when the CLI reports them; `flow status` and `flow summary` show the totals, and the new `review_budget_usd` setting stops further CLI reviews past a budget. `flow status` also lists the locked commands, plan task progress and open worktrees.
- **`flow pr-feedback`** turns a GitHub PR's unresolved review threads and failing checks, or a GitLab MR's open discussions and failed pipeline, into open findings, so the same fix gate settles them before the next push. **`flow verify --json FILE`** writes a machine-readable result, and `assets/ci/` holds GitHub Actions and GitLab CI workflows that run it on every PR.
- **Monorepos:** `flow detect` and `flow start` read workspace manifests (package.json and lerna workspaces, pnpm-workspace.yaml, Cargo workspace members, go.work, settings.gradle, Maven modules). A JavaScript workspace gets one runner command (turbo, nx, pnpm -r, npm --workspaces, yarn workspaces); a Cargo workspace gets `--workspace`; a Go workspace lists its modules; and a polyglot one runs each package's own check in turn.
- A changed schema migration needs a passing `flow run --kind migration` on the current code, not only a rollback threat; `migration_check_reason` excuses it, and `flow check pr` tells the user.
- Rust, Java/Kotlin, .NET and Rails advice is version-aware: flow reads `rust-version` or the pinned toolchain, the Maven or Gradle Java release, the target framework, and the locked Rails version, and shows only the sections for that version.
- **Evals:** removed the benchmark suites and every recorded result: the A/B runner and its task suites (`evals/repos`, `evals/tasks`), `evals/BENCHMARK.md`, the `results-*.json` files and transcripts, which git now ignores. What stays is the routing and activation harness (with a second held-out set, `--cases heldout2`), the gate attacks and the live reviewer smoke test. Answers that mention rate limits are no longer read as provider refusals.
- **`flow review all`** runs every reviewer CLI the settings name at the same time, each on its own snapshot and `review_id`, and lists a problem two of them found once, with the worse severity.
- **Azure Boards** work items (`AB#123` and `_workitems/edit/` links) as tickets, with a tracker guide, and as an export target for greenfield and migration (`az boards work-item create`, with the project's visibility checked first).
- `references/post-merge.md`: what to watch after a release, canary and rollback steps, an incident and postmortem flow, and a flow for security advisories that need code changes. The flow skill routes incidents and advisories to it.
- Security scanners: `npm audit`, `pnpm audit`, and `osv-scanner` (its config file, or any lockfile when nothing more specific is installed).
- Command detection finds the standard library's `unittest` runner and `pytest` named in `requirements*.txt` or `pyproject.toml`; with no command at the top of a monorepo, `flow start` names what each package would run.
- A changed schema migration (Django, Alembic, Rails, Prisma, Flyway, Liquibase and the like) needs a threat in the brief that says how it rolls back. UI file changes with no screenshot, recording or passing e2e run are named to the user, or refused with the new `ui_proof: require` setting.
- `flow worktree merge <task> --branch <branch>` puts a worker branch made outside flow (a harness-isolated worktree) through the same task-scope check; `flow check` names changed files no task in `plan.json` lists.
- Eval: `--activation-eval --cases heldout --tools full` (18 held-out prompts written without the descriptions' wording, with the normal coding tools in view and only read-only ones allowed), and `--trigger-eval --provider agy`.
- **Locked proof commands.** `flow start --check test='<command>'` (or the `commands` setting, or what the project's files show) fixes each check's command; only runs of those commands count. Commands that chain with `;`, `||`, `&` or a new line are refused, shell commands run with `pipefail`, and a test run counts only when its output shows tests ran and none failed (`test_evidence` for other runners).
- **`flow repro`** proves a bug fix by script: it takes the source edits out, sees the new test fail for the right reason, puts them back and sees it pass, with a journal so an interrupted run restores the code.
- **`flow verify`** reruns every locked check on the committed code (in place, or `--clean-copy` in a fresh worktree) and judges the output afresh, trusting no file flow wrote. Without a flow it uses the committed `commands` setting, so CI or a reviewer can run it. Stage 9 puts its result in the PR.
- **Bitbucket Cloud and Azure DevOps** as code hosts: detected from the remote, with host guides for opening a draft PR, reading checks and comments. The guard asks before `az repos|boards|pipelines` writes and before `curl`, `wget` or `http` send data to a host other than this machine.
- **GitLab issues** as tickets (`#12`, `group/sub/project#12`, `/-/issues/` links, self-managed hosts) with a tracker guide, and as an export target for greenfield and migration through `glab api` or a connector, with the same visibility and duplicate checks as GitHub.
- **`flow mutate`** breaks the changed lines one at a time (comparisons, equality, a dropped or added negation, `and`/`or`, booleans, 0 and 1, arithmetic) and checks the locked tests catch each break; `mutation`, `mutants` and `mutation_score` settings.
- **Signed state.** `.flow/proof.json`, `findings.json` and `baseline.json` are HMAC-signed with a key kept inside `.git`; any hand edit or deletion stops the gates until `flow start --restart`. `flow start` refuses while a flow is running on the branch, and `flow check` reports how often a branch was restarted.
- Gate settings, the plan (after `flow check plan`) and ignore rules are snapshotted at the start; relaxing any of them later fails the gates.
- **Review binding.** Each `flow prompt` carries a one-time `review_id`; `flow record-review` accepts only the reply with the latest id, on the code that prompt was made from. `verified_review` (default `risky`) asks for one review that flow runs itself through a reviewer CLI. `agy` (Antigravity) joins `claude` and `codex` as a reviewer.
- `flow prompt both` / `--mode both`: one fresh reader reviews and audits a change with no risk, saving a round.
- `flow mark` refuses `fixed` while the cited file is unchanged since the report (`--where` names another file), and a rejected blocker or hard finding must cite an existing `file:line`; `flow check pr` shows those rejections to the user.
- `flow worktree merge` refuses files outside the task's `files` in `plan.json` unless `--allow-outside`.
- Eight match-only stack flavors with 20 advisory checks (98 across 19 stacks): Rust, Java/Kotlin, .NET, Rails, SQL migrations, Docker, Terraform, Kubernetes. Command detection for Maven, Gradle, .NET and Ruby, and security scanner detection (`semgrep`, `gitleaks`, `brakeman`, `bandit`, `cargo audit`, `govulncheck`, `pip-audit`, `trivy`, `checkov`) for `--check security`.
- `references/release-safety.md` (mixed versions, rollback, expand-migrate-contract, contracts, flags) and `references/accessibility.md` (WCAG 2.2 AA), opened from the plan stage.
- Plugin icon, keywords and declared network hosts; `.claude-plugin/marketplace.json` with a one-step install line; full Antigravity manifest (`$schema`, version, logo, keywords). `tools/release.py check` verifies all three manifests agree.
- Reproducible release package (fixed timestamps and modes, tracked files only), a CycloneDX 1.6 bill of materials, `SHA256SUMS`, and a signed build provenance attestation for both in the release workflow. `release.py new` also runs the eval dry run and `claude plugin validate`. CI pins the CLI versions it installs.
- Red-team guard suite (`tests/test_guard_redteam.py`) covering Claude, Codex (`shell` lists, `apply_patch`) and Antigravity payloads.
- Ten near-neighbour trigger cases and six near-neighbour distractor skills (39 cases, 12 distractors).
- `--gate-attacks` (also part of `--dry-run`, so CI runs it): 35 scripted shortcuts against the gates, each in its own repository, must be refused for their expected reason while honest work reaches READY.
- `--activation-eval`: each prompt goes to a headless Claude Code session with this plugin and a generated plugin of the 12 look-alike skills loaded, and the first `Skill` call the harness makes is graded. `--trials N` for both trigger modes, with per-trial accuracy and unstable cases. Reports keep only the skills under test, never the machine's own skill names or paths. A usage limit or outage stops the run and marks it incomplete instead of counting as wrong answers.
- `ruff.toml` with security, bug and upgrade rules; CI lints the whole repo, validates the plugin and marketplace with `claude plugin validate --strict --profile directory`, and tests on macOS too.
- Native strict-validated plugin manifests for **Claude Code** (`.claude-plugin/plugin.json`, `hooks/hooks.json`, validated via `claude plugin validate --strict`) and **Antigravity** (`plugin.json`, `hooks.json`) alongside `npx skills add` support.
- Bundled subagents in `skills/triplepstack-flow/assets/agents/` (kept in sync with `agents/` by `tools/release.py check`) and `flow install-agents [--target claude|antigravity|codex|all] [--scope project|user] [--dry-run] [--uninstall]` so `npx skills add` installs can register all 4 subagents cleanly.
- Opt-in bundled `PreToolUse` guard hook (`skills/triplepstack-flow/scripts/guard.py`) and `flow install-hooks [--target claude|antigravity|codex|all] [--scope project|user] [--dry-run] [--uninstall]` protecting `.flow/{proof,findings,baseline}.json` and gating `git push`, `gh pr/issue create`, `gh/glab merge`, `acli jira workitem create`, and `export --go`.
- `flow compound [--write <path>]` and `references/compound.md` (institutional memory loop distilling settled invariants, threats, and fixed review/audit lessons into secret-scrubbed Markdown notes for `docs/solutions/` or `AGENTS.md`/`CLAUDE.md`).
- `flow worktree create|merge|clean|list` managing isolated git worktrees under `.flow/worktrees/` plus `references/visual-proof.md` and a post-PR CI/review loop in `stages/9-pr.md`.
- Skill trigger/routing evaluation dataset (`evals/triggers.json` with 29 cases + 6 competing third-party distractor skills) and `--trigger-eval` mode in `evals/run_eval.py` (plus `trigger-eval` and `suite` options in `live-eval.yml`).
- Token/cost telemetry (`input_tokens`, `output_tokens`, `cache_read_tokens`, `cache_write_tokens`, `total_tokens`, `cost_usd`, `num_turns`), `--trials N`, `--transcripts-dir`, and aggregate baseline-vs-skill ROI deltas (`pass_rate_delta`, `token_ratio`, `cost_ratio`, `seconds_ratio`) in `evals/run_eval.py`.
- Dedicated `references/audit-guide.md` and automatic `.flow/proof.json` run summaries in `--mode audit` prompts so Audit checks goal completion and real proof rather than duplicating Review.
- Round-2+ review prompts include previously rejected findings (as untrusted context to verify) to reduce review oscillation.
- `flow doctor` (runtime, git, settings, and optional CLI check), `flow status` (session resumption with current stage, completed gates, open findings, and next stage file), and `flow summary` (session telemetry).
- Context-scoped Q4 2026 subagents in `agents/`: read-only `triplepstack-reviewer` & `triplepstack-auditor` (`omitClaudeMd: true`, `effort: high`, `maxTurns: 15`), fast read-only `triplepstack-explorer` (`effort: low`, `maxTurns: 12`; it runs on the session's model), and worktree-isolated `triplepstack-worker` (`isolation: worktree`, `effort: medium`, `maxTurns: 25`), with single-agent-first orchestration and zero persona/praise slop.
- Four new version-aware stack flavors with 24 advisory checks: **React** (`19.3.1`), **Next.js** (`16.5.2`), **Go** (`1.26`, detected from `go.mod`), and **FastAPI** (`0.168.4`).
- Immutable `.flow/baseline.json` written by `flow start` to prevent silent downgrades of `kind`, `checks`, `risk`, `size`, `stages`, `base`, or `tickets` in `brief.json`.
- AAIF `agentskills.io` `license: MIT` and `compatibility:` frontmatter on all three `SKILL.md` files (verified by `tools/release.py check`) and `<untrusted_goal>`/`<untrusted_diff>` XML delimiters in review/audit prompts.
- Modularized `skills/triplepstack-flow/scripts/flow.py` into focused stdlib modules (`git_ops.py`, `tickets.py`, `review.py`, `gates.py`, `guard.py`, `flow.py`).
- Parallelized `tests/run.py`, and added `ruff` lint and `--dry-run` evals to CI.
- Added Antigravity setup instructions to the Jira and Linear tracker docs.

### Changed

- **Gates trust less.** Every gate needs the signing key and baseline `flow start` sets up. A repro or a break must run the locked test command (it may add arguments that pick tests, no shell syntax), and a repro's output must show tests. A test command in the settings wins over `--check`, and an inline program (`python -c`, `node -e`) is refused as a test command. flow's own review must be of the current code (or the last round's, when the round limit was reached), and the post-review edit check also applies when an audit follows. Audit evidence is a proof run of a real check or a screenshot or recording file, not any file or `ls`. Check runs drop variables that load code into every process (`PYTHONPATH`, `NODE_OPTIONS`, `LD_PRELOAD` and the like).
- The weakened-test check counts lost assertions per hunk, catches an early `return` anywhere before the first assertion, and flags added `if False:`, swallowed `AssertionError`s and empty `catch {}` blocks; every test change the brief excuses must be named in the PR text.
- The reviewer CLI gets only its own sign-in variables (no cloud keys, database URLs or other tokens), and flow records which binary ran and why it may be a stand-in.
- With no risk, review and audit run as one pass (`flow prompt both`) by default; `flow start` says so.
- **The base, the checks and the reviewers are pinned at `flow start`.** The base commit is kept, so pointing the base branch at the work no longer empties the diff (`flow check` says when the branch moved). Every check the `commands` setting names is locked even when `--check` leaves it out, and a command other than the project's own is named to the user. The reviewer CLIs on PATH are recorded; a review by a different binary, one in a temporary folder or the project, or a small script does not count as flow-run (list an unusual install in the new `trusted_reviewers` setting). The `verified_review` rule now covers the audit of a risky change too.
- **The PR gate needs `flow verify`.** With locked checks, `flow check pr` needs everything committed and a passing `flow verify` of that commit, kept as a signed proof entry.
- Inline programs are found however the flags are spelled (`python -Bc`, `-cprint(1)`, `node --eval=`, `bash -ec`, awk programs) for every check kind, `flow perf` and audit citations. An e2e run counts as UI evidence only when it is the locked e2e command or shows test results. A cited screenshot or recording must start with its format's bytes and be made after `flow start`.
- `flow mutate --max` can only raise the number of breaks, and the gate checks that as many were tried as the setting asks. The mutator also flips unspaced comparisons, `is`/`is not`/`not in`/`!`, and 0/1 constants.
- Lost assertions are counted per hunk with moved lines matched across hunks; only call-shaped assertions count (`assert_checked = True` is not one), strings are masked, and a table-driven rewrite is excused only by the cases its table lists. Comments are masked for Rust, Java, Kotlin, C#, Swift, Ruby, shell, SQL and the like.
- A blocker fixed after the last allowed review or audit round is never taken on trust: the gate stops and asks the user to allow one more round.
- Settings that are whole numbers (`small_lines`, `max_rounds`, `max_parallel`, `pr_words`, `pr_diagrams`) refuse fractions, zero and negatives; state files are written through unique temporary files.
- GitLab issue bodies go through `glab api -F description=@<file>`, not the command line.
- Antigravity agents are native: `subagent: true`, Antigravity tool names in `tools` and `disallowedTools`, no model tier it rejects. The root `hooks.json` uses a relative command and Antigravity's tool names; Codex gets its own hook matcher. `flow install-agents --target codex` says the limits there are advice only.
- The guard judges script files and `python -m` modules by what they contain, reads combined and attached interpreter flags, runner prefixes (`uv run`, `poetry run`, `npx` and the like), awk, and `curl -sd`; it asks before hook configuration changes, denies reads of flow's key folder (also through `Read`, `Grep` and Antigravity's `view_file`), and denies edits to an installed copy of flow from another project.
- The guard hook is rewritten around a shell tokenizer. It refuses code that loads flow's modules and calls a signing function or swaps one of flow's functions, however it reaches an interpreter (inline, heredoc, here-string, script file, stdin, a pipe, `runpy`, a path named in inline code, or a copy made in the same command), refuses changes to an installed copy of flow's scripts or hooks (a plugin cache or skills folder), asks before edits to the files that register hooks and before decoded text is piped into an interpreter, and follows `cd`, variables, heredocs, `-c`/`eval` and interpreter code, matches `.flow` by glob, protects the signing key, asks before tracker and code-host MCP writes and before edits to `.triplepstack/settings.json`, and covers `NotebookEdit`, `Read` and Antigravity's tool names. The hook and agent installer moved to `installer.py`.
- The guard reads what earlier commands print into a pipe or a process substitution (`echo ... | bash`, `cat <<EOF | python3`, `bash <(...)`, a script written and run in the same command), denies whole-folder reads and copies of `.git` (where the signing key lives), any import of flow's modules from outside flow, every `open()` write mode and `os.open`, and `cp -t` into an installed copy; it reads `az` with leading options, Antigravity's `mcp_` tool names and connectors named by an id (`CreateIssue`, `MergePullRequest`), and a here-document's question no longer hides a later deny. `TRIPLEPSTACK_ALLOW_REMOTE=1` covers pushes and PRs only, never hook, settings or decoded-code questions.
- Agents list Antigravity's CLI tool names (`read_file`, `write_file`, `edit_file`) beside its IDE ones, and no subagent may call `call_mcp_tool`. The README and stage files say what each harness enforces, and the explore stage starts scouts on the harness's fast model tier.
- Agent files installed for Codex and Antigravity carry only `name` and `description` plus a plain read-only or edit-scope line, instead of Claude-only frontmatter. Stage files name the plugin agents as `triplepstack:<agent>`.
- Review prompts wrap every untrusted section (goal, proof, rejections, repo-local flavors, diff) in tags carrying a random id, and redact secrets (cloud keys, tokens, JWTs, private keys, credentials in URLs) from diffs and compound notes. More secret files (`*.env`, `.envrc`, `.git-credentials`, `kubeconfig`, `*.tfvars`, `*.tfstate`) and agent config files never reach a reviewer.
- Weakened-test detection also flags early returns, commented-out and self-equal assertions, and `test_changes` entries without a reason. A free-text `done_when` proof no longer counts; it must be a proof run or a file in the project.
- The A/B eval grades weakened tests the same way for both arms, and the Codex flow arm gets the subagents installed.
- `SKILL.md` descriptions say what each skill is not for. Installing hooks and agents from an `npx skills` install starts with `--dry-run` and the user's yes.
- Skill descriptions name the exact triggers each skill handles (`triplepstack-flow` no longer says "non-trivial", since it has a small mode).
- Greenfield and migration save each answer as it comes so an interrupted interview can resume from the map; migration explore subagents receive the old project path and flow entries; finding kinds are defined inline where assigned.
- Limits in stage files reference their setting (`small_lines`, `max_parallel`, `max_rounds`) instead of hardcoding defaults.

### Fixed

- Tests close their zip files and process pipes, and the eval tests no longer print. `tests/run.py` splits large test files by class so they run in parallel, and fails a run that prints a `ResourceWarning`.
- The eval harness no longer takes Claude Code's informational `rate_limit_event` for a refusal, and never names a skill of the machine's own in a report or transcript.
- `export_snapshot()` in `review.py` now uses a throwaway index + `git checkout-index` instead of `git archive` so `.gitattributes` `export-ignore` rules cannot silently strip `tests/` or source files from external reviewer snapshots.
- `SECRET_FILE` in `git_ops.py` exempts non-secret template files (`.env.example`, `.env.sample`, `.env.template`, `.env.dist`) while continuing to exclude `.env`, `.env.local`, and private keys.
- `gate_audit()` in `gates.py` deterministically verifies cited `proof <N>` references in `brief.json` `done_when[].proof` against `.flow/proof.json` (existence, exit 0, non-noop, current tree).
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
- A failed `flow start` no longer sets the previous work aside before checking its commands.
- `issues.py` writes through a unique temporary file, so two runs cannot clobber each other's output.
- The live-eval workflow passes its inputs to the shell as variables instead of pasting them into the script; all actions are pinned to commit SHAs and checkouts do not keep credentials.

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

[Unreleased]: https://github.com/tripleP16/triplepstack/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/tripleP16/triplepstack/compare/v0.2.1...v0.3.0
[0.2.1]: https://github.com/tripleP16/triplepstack/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/tripleP16/triplepstack/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/tripleP16/triplepstack/releases/tag/v0.1.0
