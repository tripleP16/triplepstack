# Live Empirical Benchmark Report (`triplepstack` v0.2.1)

**Date:** 2026-12-23  
**Harness:** Claude Code `2.1.356` (`claude --model sonnet`), Python `3.10.17`, Node `24.11.0`, TypeScript `7.0.2` (`tsc --noEmit`)  
**Raw artifacts:** [`results-triggers.json`](results-triggers.json), [`results-ab.json`](results-ab.json)

---

## 1. Plugin Validation (Claude Code Strict)

Command: `claude plugin validate --strict --json .`

- **Result:** `success: true`, **0 errors, 0 warnings**
- **Auto-registered:** 3 skills (`triplepstack-flow`, `triplepstack-greenfield`, `triplepstack-migration`), 4 isolated subagents (`triplepstack-reviewer`, `triplepstack-auditor`, `triplepstack-explorer`, `triplepstack-worker`), and 1 `PreToolUse` guard hook (`guard.py`).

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

## 3. Live Skill Trigger / Routing Eval (with 6 Competing Distractor Skills)

Command: `python3 evals/run_eval.py --trigger-eval --provider claude --model sonnet --out evals/results-triggers.json`

Evaluated discovery frontmatter (`name` + `description` only, isolated `--safe-mode`) across **29 prompts** (16 positive, 8 cross-skill/distractor boundaries, 5 pure negatives) competing against **6 third-party distractor skills** (`frontend-design`, `sql-query-tuning`, `docker-compose-setup`, `openapi-doc-gen`, `accessibility-audit`, `release-notes-writer`).

| Skill | TP | FP | FN | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|
| `triplepstack-flow` | 8 | 0 | 0 | **1.00** | **1.00** | **1.00** |
| `triplepstack-greenfield` | 5 | 0 | 0 | **1.00** | **1.00** | **1.00** |
| `triplepstack-migration` | 6 | 0 | 0 | **1.00** | **1.00** | **1.00** |
| **Overall (29 cases)** | **29/29** | — | — | **100.0% accuracy** | **0.0% negative FPR** | — |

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

## 5. Additional Live Stress Tests (Real Implicit `Skill` Activation & Symptom-Only A/B)

### A. Real Implicit `Skill` Activation inside `claude --plugin-dir .` (No Router Prompt)
Tested whether Claude Code (`sonnet`) actually invokes the `Skill` tool on its own from terse, realistic user prompts with no skill names mentioned:
- **10 terse/messy prompts (8 positive across all 3 skills, 2 general negatives):** **10/10 (100%)** exact `triplepstack:*` `Skill` activations, **0** false triggers.
- **6 adversarial prompts with a competing SWE plugin loaded simultaneously** (`competitors:git-commit-helper`, `competitors:security-audit`, `competitors:pr-writer`, `competitors:api-docs-gen`): **6/6 (100%)** — Claude routed commit-message, OWASP compliance scan, and PR-body-only prompts to the competing plugin and routed ticket/bug-repro prompts to `triplepstack:triplepstack-flow`.

### B. Symptom-Only (Under-Specified) Paired A/B on 3 Multi-File Repos
Re-ran `ts-rbac-document-vault`, `py-billing-subscription-engine`, and `py-webhook-gateway-security` with terse incident-symptom prompts (no function names or enumerated edge cases):
- **Baseline:** 1/3 (33.3%) hidden verify pass (`py-webhook-gateway-security`), avg 290.3 non-test LOC, 98.3s, \$0.30.
- **`triplepstack-flow` (`full`):** 1/3 (33.3%) hidden verify pass (`pass_rate_delta = 0.0`), 3/3 `flow check proof` READY, avg **245.7 non-test LOC (-15.4% smaller diffs)**, 362.2s, \$1.00 (3.3× cost).
- **Honest interpretation:** On ~500 LOC repos, frontier Sonnet already reads the entire codebase in 1–2 turns, and headless runs disable Stage 2 Refine (where API/error choices would be clarified with the user). Demonstrating positive `pass_rate_delta > 0` requires larger multi-thousand-LOC real OSS repositories (e.g. SWE-bench Pro) where single-shot baselines miss distant callers or introduce regressions.

