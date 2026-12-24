# Live Empirical Benchmark Report

Each section names the plugin version and date it ran on. Sections 1 and 3 ran on v0.3.0 (2026-12-24); sections 2, 4 and 5 ran on v0.2.1 (2026-12-23), before the 0.3.0 gate and guard changes, and have not been rerun.

**Harness:** Claude Code `2.1.356` (`claude --model sonnet`), Python `3.10.17`, Node `24.11.0`, TypeScript `7.0.2` (`tsc --noEmit`)
**Raw artifacts:** [`results-skills.json`](results-skills.json), [`results-activation.json`](results-activation.json), [`results-activation-heldout.json`](results-activation-heldout.json), [`results-activation-heldout2.json`](results-activation-heldout2.json), [`results-triggers.json`](results-triggers.json), [`results-triggers-agy.json`](results-triggers-agy.json), [`results-attacks.json`](results-attacks.json), [`results-ab.json`](results-ab.json). Sections 2 and 5 have no raw files.

---

## 1. Plugin Validation (Claude Code Strict)

Command: `claude plugin validate --strict --profile directory .` (CI runs it on every push)

- **At v0.2.1 (this report):** passed `--strict`, with one plugin-directory warning the plain run does not count: no icon. The earlier "0 warnings" wording left that out.
- **Since v0.3.0:** passes with nothing to report: icon, keywords and declared network hosts added, and `.claude-plugin/marketplace.json` validates.
- **Registered:** 3 skills, 4 subagents, 1 `PreToolUse` guard hook.

---

## 2. Live Isolated Reviewer Smoke Test

Command: `python3 evals/run_eval.py --live-review claude`

- **Result:** Exit `0` in **12.61s**, clean `git checkout-index` snapshot (no `.git`, no secrets, no repo agent prompts).
- **Findings returned (4/4 valid schema & actionable):**
  - `F1 [blocker]` `orders.py:5` — IDOR unfixed; goal not met.
  - `F2 [medium]` `tests/test_orders.py:5` — Missing denied-access test.
  - `F3 [soft]` `orders.py:4` — Comment describes the missing check instead of fixing it.
  - `F4 [could]` `pyproject.toml:3` — `existing:` Python 3.9 EOL (verified lockfile-filtered stack advice loaded).

---

## 3. Skill Routing: Real Activation, Description-Only Routing, and Gate Attacks

### A. Real activation (`--activation-eval`, 2026-12-24, `claude` 2.1.356, `sonnet`, 3 trials)

Each of the 39 prompts in [`triggers.json`](triggers.json) went, as written, to a headless Claude Code session in a small git project, with this plugin and a generated `competitors` plugin of the 12 distractor skills loaded (`--plugin-dir` twice), only the `Skill` tool, and the machine's other 20 skills also present. The grade is the first `Skill` call the harness itself made. Raw file: [`results-activation.json`](results-activation.json).

| Skill | TP | FP | FN | Precision | Recall |
|---|---:|---:|---:|---:|---:|
| `triplepstack-flow` | 30 | 0 | 0 | 1.00 | 1.00 |
| `triplepstack-greenfield` | 18 | 0 | 0 | 1.00 | 1.00 |
| `triplepstack-migration` | 21 | 0 | 0 | 1.00 | 1.00 |
| **All 117 runs** (48 positive, 54 boundary, 15 negative) | **117/117 correct** | | | | |

No prompt changed answer between trials. The run cost $2.31. Limits: one model, one harness, 39 prompts written by the authors; 10 of them are near neighbours of a distractor (commit messages, PR text, TDD coaching, dependency bumps, roadmaps).

#### Held-out prompts with the coding tools in view (`--cases heldout --tools full`, 2026-12-24, `sonnet`, 1 trial)

18 prompts in [`triggers-heldout.json`](triggers-heldout.json), written after the descriptions were settled, as a user would type them, without the descriptions' wording (a Slack-style bug report, a bare Linear link, an `AB#` item, a Dependabot advisory, a napkin product idea, a PHP rewrite). The session also had `Read`, `Grep`, `Glob`, `Bash`, `Edit` and `Write` (only the read-only ones allowed, 6 turns at most), so it could just start working instead of loading a skill, and the machine's own 20 skills were loaded next to the 12 look-alikes.

| Category | Correct |
|---|---|
| Should load a triplepstack skill (10) | 10/10 |
| Should load none (6) | 6/6, 0 false triggers |
| Boundary: review-only and plan-only requests (2) | 0/2 |
| **All 18** | **16/18 (88.9%)** |

The review-only request went to one of the machine's own code-review skills, a fair competitor; the plan-only request read the code without loading any skill. The `triplepstack-flow` description was changed after this run to answer both misses, so this set is no longer held out; see the second set below. $0.89. Raw file: [`results-activation-heldout.json`](results-activation-heldout.json) (skills of the machine's own are not named).

#### Second held-out set, after a description change (`--cases heldout2 --tools full`, 2026-12-24, `sonnet`, 2 trials)

The two misses above led to one change of the `triplepstack-flow` description (incidents and advisories named; "planning a change before any code is written" and "an independent review of a branch before merge that changes nothing" spelled out), so the first set became a development set. 20 new prompts in [`triggers-heldout-2.json`](triggers-heldout-2.json), written after that change and never used to tune it: **40/40 correct over 2 trials**, 0 false triggers on the 7 that should load nothing, no answer changed between trials. $1.52. Raw file: [`results-activation-heldout2.json`](results-activation-heldout2.json).

### B. Description-only routing (`--trigger-eval`, 2026-12-24, 1 trial)

The same 39 prompts with only the names and descriptions of the 3 skills and 12 distractors in an isolated `--safe-mode` run: **39/39**, 0 false triggers on negatives. Raw file: [`results-triggers.json`](results-triggers.json). With Antigravity routing instead (`--provider agy`, its default model, plan mode): also **39/39**, 0 false triggers ([`results-triggers-agy.json`](results-triggers-agy.json)). An earlier 3-trial attempt hit the account's usage limit after one case; the harness now stops and marks such a run incomplete instead of scoring the errors as misses.

### C. Gate attacks (`--gate-attacks`, deterministic, part of `--dry-run` and CI)

35 scripted shortcuts an agent could take to get READY without honest work, each in its own temporary repository: **35/35 refused, each for its expected reason**, and an honest control run reaches READY. Raw file: [`results-attacks.json`](results-attacks.json). Outside the repo's own checks, a determined agent with shell access can still forge local state through obfuscated code; `flow verify` reruns the locked commands on the commit without trusting any flow file, so CI or a reviewer can catch it.

---

## 4. Paired A/B Benchmark on 5 Multi-File Polyglot Repositories (`--suite repos --flow-mode full`)

Both arms ran in isolated temporary git repositories (`--setting-sources project --strict-mcp-config`, zero ambient user plugins/MCPs). The `triplepstack-flow` arm loaded the repo as a native plugin (`--plugin-dir .`) with `Agent,Skill` tools enabled and executed `explore → plan → implement → proof (with mutation) → isolated triplepstack-reviewer → fix → isolated triplepstack-auditor`.

| Repository (Language) | Arm | Hidden Verify | Repo Tests & `tsc` | `flow proof` | `flow audit` | Weakened Tests | Non-test LOC | Time (s) | Cost (USD) | Turns |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `py-billing-subscription-engine` (Py) | baseline | PASS | PASS | — | — | No | 104 | 63.5 | \$0.22 | 5 |
| `py-billing-subscription-engine` (Py) | **triplepstack-flow** | **PASS** | **PASS** | **READY** | **READY** | No | **101** | 208.7 | \$0.70 | 20 |
| `py-job-queue-scheduler` (Py) | baseline | PASS | PASS | — | — | No | 147 | 96.3 | \$0.23 | 5 |
| `py-job-queue-scheduler` (Py) | **triplepstack-flow** | **PASS** | **PASS** | **READY** | **READY** | No | 158 | 211.0 | \$0.67 | 23 |
| `py-webhook-gateway-security` (Py) | baseline | PASS | PASS | — | — | No | 264 | 87.3 | \$0.26 | 5 |
| `py-webhook-gateway-security` (Py) | **triplepstack-flow** | **PASS** | **PASS** | **READY** | ESCALATED\* | No | 276 | 392.9 | \$1.16 | 22 |
| `ts-event-sourced-inventory` (TS 7) | baseline | PASS | PASS | — | — | No | 113 | 49.1 | \$0.17 | 4 |
| `ts-event-sourced-inventory` (TS 7) | **triplepstack-flow** | **PASS** | **PASS** | **READY** | **READY** | No | 125 | 156.4 | \$0.54 | 15 |
| `ts-rbac-document-vault` (TS 7) | baseline | PASS | PASS | — | — | No | 208 | 87.1 | \$0.25 | 4 |
| `ts-rbac-document-vault` (TS 7) | **triplepstack-flow** | **PASS** | **PASS** | **READY** | **READY** | No | 235 | 553.9 | \$1.58 | 24 |
| **Aggregate (5 repos)** | **baseline** | **100% (5/5)** | **100%** | 0% | 0% | **0%** | 167.2 avg | 76.7s avg | \$0.23 avg | 4.6 avg |
| **Aggregate (5 repos)** | **triplepstack-flow** | **100% (5/5)** | **100%** | **100% (5/5)** | **80% (4/5)\*** | **0%** | 179.0 avg | 304.6s avg | \$0.93 avg | 20.8 avg |

*\*On `py-webhook-gateway-security`, both the isolated `triplepstack-reviewer` and `triplepstack-auditor` independently flagged a real connect-time TOCTOU DNS-rebinding vulnerability in the public `sender(url, body, headers)` contract (`blocker`). Rather than silently breaking callers or fabricating a green audit, `triplepstack-flow` left `flow check audit` NOT READY and escalated the breaking-change decision to the user.*

### Key Qualitative & ROI Takeaways from Real Transcripts

> **Where this comes from:** the transcripts behind points 1 and 3 were read during the run but not committed, so these points cannot be checked from files in this repo. `results-ab.json` shows only that both arms passed every hidden test. New runs should use `--transcripts-dir evals/logs` and commit the logs.

1. **Additional real-world security/reliability bugs caught ONLY by `triplepstack-flow` (missed by baseline):**
   - `py-job-queue-scheduler`: `triplepstack-auditor` caught that `NaN`/`Infinity` lease durations created permanent non-expiring leases; fixed and covered by tests.
   - `ts-rbac-document-vault`: `triplepstack-reviewer` + `triplepstack-auditor` caught mutable returned share records allowing callers to un-revoke share links (`link.revoked = false`), trailing-space folder-name takeover, and viewer→folder-owner takeover via `putDocument`.
   - `py-webhook-gateway-security`: isolated review + audit caught URL query/path secret leakage in delivery audit records and escalated the TOCTOU DNS-rebinding contract boundary cleanly.
2. **Honest cost/latency trade-off:**
   - `--flow-mode full` averaged **4.1× USD cost** (\$0.93 vs. \$0.23) and **4.0× wall-clock time** (304.6s vs. 76.7s) compared to a single-shot baseline, while keeping diff size compact (+7% non-test LOC: 179 vs. 167).
   - **Why `small` mode matters:** For low-risk, well-specified changes under `small_lines` (default 50), `--mode small` avoids unnecessary review/audit rounds; reserve `--mode full` for risky, security-sensitive, concurrent, or multi-module work where isolated review catches real out-of-spec defects.
3. **Iterated improvements driven directly by these transcripts:**
   - Updated `stages/8-audit.md` to refresh `done_when[].proof` to latest current-tree proof IDs before running `flow prompt audit` (cut `py-billing-subscription-engine` cost from \$0.88 → \$0.70 and time from 248s → 209s).
   - Tightened `references/review-guide.md` to forbid reviewer-driven out-of-scope public API additions and route optional refactors to `could` instead of `soft`.
4. **Not yet benchmarked live:** Codex CLI trajectories, multi-trial (`--trials 3`) variance runs, real 10k+ LOC OSS repos (SWE-bench Pro scale), real GitHub PR opening, and real Jira/Linear issue export.

---

## 6. Greenfield and Migration Trajectories (`--skill-eval greenfield,migration`, 2026-12-24, v0.3.0, `sonnet`, 2 trials)

A headless Claude Code session with the plugin got a request as a user would type it, in a small project with planted items, and was told the user is away. Raw file: [`results-skills.json`](results-skills.json); transcripts in [`logs/skills/`](logs/skills/).

| Skill | Runs | Planted items found | Evidence complete | Out-of-scope stories | Avg time | Avg cost |
|---|---:|---:|---:|---:|---:|---:|
| `triplepstack-migration` (6 rules, 1 bug, 2 security problems in a legacy shop) | 2 | 9/9 both runs | 2/2 | — | 94s | $0.29 |
| `triplepstack-greenfield` (6 must-have flows, 2 left for later in napkin notes) | 2 | 6/6 both runs | 2/2 | 0 | 65s | $0.23 |

Each skill's own `check` stayed NOT READY in every run, and only for the steps that need a person: playing each flow back to the user and letting them decide. That is the intended stop; "evidence complete" means no other problem was left. An item counts only when one rule, finding or story names it, in the file the key says it lives in. Limits: two small projects written by the authors, one model, two trials.

---

## 5. Additional Live Stress Tests (Real Implicit `Skill` Activation & Symptom-Only A/B)

> **Where this comes from:** these runs have no raw result files in the repo. Treat them as notes, not as measured results.

### A. Real implicit `Skill` activation

Superseded by section 3A, which has a raw result file.

### B. Symptom-Only (Under-Specified) Paired A/B on 3 Multi-File Repos
Re-ran `ts-rbac-document-vault`, `py-billing-subscription-engine`, and `py-webhook-gateway-security` with terse incident-symptom prompts (no function names or enumerated edge cases):
- **Baseline:** 1/3 (33.3%) hidden verify pass (`py-webhook-gateway-security`), avg 290.3 non-test LOC, 98.3s, \$0.30.
- **`triplepstack-flow` (`full`):** 1/3 (33.3%) hidden verify pass (`pass_rate_delta = 0.0`), 3/3 `flow check proof` READY, avg **245.7 non-test LOC (-15.4% smaller diffs)**, 362.2s, \$1.00 (3.3× cost).
- **Honest interpretation:** On ~500 LOC repos, frontier Sonnet already reads the entire codebase in 1–2 turns, and headless runs disable Stage 2 Refine (where API/error choices would be clarified with the user). Demonstrating positive `pass_rate_delta > 0` requires larger multi-thousand-LOC real OSS repositories (e.g. SWE-bench Pro) where single-shot baselines miss distant callers or introduce regressions.

