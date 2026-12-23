# Empirical Agent Evaluation Harness

Unit tests with fake CLI stubs verify that `flow.py` works—they do **not** prove that real LLMs follow `triplepstack-flow` cleanly or produce better code than an unassisted baseline.

This harness supports three modes:

1. **Dry-run fixture check (CI-safe, no API calls):** verifies every benchmark task fails on the initial buggy repo and passes with its reference fix, and checks that `flow.py` detects and gates the repo cleanly.
   ```sh
   python3 evals/run_eval.py --dry-run
   ```

2. **Live reviewer smoke test:** runs `flow.py review <claude|codex>` against a real seeded diff to verify CLI flags, snapshot isolation, and JSON output parsing against the installed provider binary.
   ```sh
   python3 evals/run_eval.py --live-review claude
   python3 evals/run_eval.py --live-review codex
   ```

3. **A/B trajectory benchmark (baseline vs. `triplepstack-flow`):** executes each task twice in fresh temporary repositories—once with a plain prompt (`baseline`) and once with `triplepstack-flow`—then grades both against hidden verification tests (`verify.py`) and checks for test weakening, gate compliance, diff size, and wall-clock latency. Pass `--flow-mode full` to evaluate the full delivery loop (including Review, Fix, and Audit).
   ```sh
   python3 evals/run_eval.py --provider claude --task all --out evals/results.json
   python3 evals/run_eval.py --provider claude --flow-mode full --task all --out evals/results-full.json
   ```

## Grading Criteria

Each A/B run records:
- `hidden_tests_passed`: whether the hidden verification suite passes (not visible to the agent).
- `repo_tests_passed`: whether the project's own test suite passes.
- `tests_weakened`: whether `flow.py`'s `weakened_tests()` flags skipped/deleted/tautological tests.
- `flow_proof_ready`: (skill arm) whether `flow.py check proof` exits `READY`.
- `changed_lines`: non-test changed line count (detects bloat/over-engineering).
- `seconds`: wall-clock duration.
