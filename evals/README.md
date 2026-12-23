# Empirical Agent Evaluation Harness

Unit tests with fake CLI stubs verify that `flow.py` works—they do **not** prove that real LLMs route to the right skill, follow `triplepstack-flow` cleanly, or beat an unassisted baseline on pass rate and token ROI.

This harness supports four modes:

1. **Dry-run fixture & trigger check (CI-safe, no API calls):** verifies all 10 benchmark tasks fail on the initial buggy repo and pass with their reference fix, checks `flow.py` detection and test-weakening gates, and validates [`triggers.json`](triggers.json) against all three `SKILL.md` frontmatters.
   ```sh
   python3 evals/run_eval.py --dry-run
   ```

2. **Trigger / routing evaluation (discovery precision & recall):** evaluates whether a live provider selects the right skill (`triplepstack-flow`, `triplepstack-greenfield`, `triplepstack-migration`, or `null`) across positive, negative, and cross-skill boundary prompts in [`triggers.json`](triggers.json).
   ```sh
   python3 evals/run_eval.py --trigger-eval --provider claude --out evals/triggers-results.json
   ```

3. **Live reviewer smoke test:** runs `flow.py review <claude|codex>` against a real seeded diff to verify CLI flags, snapshot isolation, and JSON output parsing against the installed provider binary.
   ```sh
   python3 evals/run_eval.py --live-review claude
   python3 evals/run_eval.py --live-review codex
   ```

4. **A/B trajectory benchmark (baseline vs. `triplepstack-flow`):** executes each task in fresh temporary repositories—once with a plain prompt (`baseline`) and once with `triplepstack-flow`—then grades both against hidden verification tests (`hidden_verify`) and summarizes pass rate, latency, token usage, cost, and ROI deltas. Supports `--trials N`, `--flow-mode full`, and `--transcripts-dir <dir>` to retain full stdout/stderr logs.
   ```sh
   python3 evals/run_eval.py --provider claude --task all --trials 3 --transcripts-dir evals/logs --out evals/results.json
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
- `input_tokens`, `output_tokens`, `cache_read_tokens`, `cache_write_tokens`, `total_tokens`, `cost_usd`, `num_turns`: provider usage telemetry (when emitted by the CLI), aggregated with `pass_rate_delta`, `token_ratio`, `cost_ratio`, and `seconds_ratio` in `summary.delta`.
