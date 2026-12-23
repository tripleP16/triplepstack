# Empirical Agent Evaluation Harness

Unit tests with fake CLI stubs verify that `flow.py` works—they do **not** prove that real LLMs route to the right skill in a crowded registry, follow `triplepstack-flow` cleanly with isolated subagents, or beat an unassisted baseline on realistic multi-file polyglot repos.

## Benchmark Suites

- **`--suite repos` (default for A/B):** 4 realistic multi-file, polyglot repositories under `evals/repos/` (Python + strict TypeScript 7 / Node 24) with interconnected modules, passing baseline test suites, strict typechecks (`tsc --noEmit`), and hidden regression/security/concurrency verifiers:
  1. `py-billing-subscription-engine` (Python, 9 files): multi-tenant invoice isolation, exact `Decimal` proration, coupon stacking/expiry, and concurrent idempotent webhook payments.
  2. `ts-rbac-document-vault` (TypeScript strict, 9 files): path canonicalization & prefix-collision defense, recursive folder revocation + share-link invalidation, and tenant-isolated batch export.
  3. `py-job-queue-scheduler` (Python, 8 files): monotonic fencing tokens for lease-expiry split-brain, atomic concurrent job claiming, dead-letter routing, and delayed-job starvation.
  4. `ts-event-sourced-inventory` (TypeScript strict, 8 files): atomic multi-SKU reservation rollback, automatic TTL expiry reclamation, optimistic concurrency (`expectedVersion`), and idempotent cancellation/fulfillment.
- **`--suite smoke`:** 10 lightweight inline Python fixtures under `evals/tasks/` for fast CI regression checks.

## Modes

1. **Dry-run fixture & trigger check (CI-safe, no API calls):** verifies all 4 polyglot repos and all 10 smoke fixtures pass their baseline tests, fail hidden verification initially, and pass hidden verification + typechecks with their reference fix without weakening tests; validates [`triggers.json`](triggers.json) (29 cases + 6 competing third-party distractor skills).
   ```sh
   python3 evals/run_eval.py --dry-run
   ```

2. **Trigger / routing evaluation (with competing distractors):** evaluates discovery precision, recall, and false-positive rate against 6 competing non-triplepstack skills using isolated `--safe-mode` inference.
   ```sh
   python3 evals/run_eval.py --trigger-eval --provider claude --out evals/results-triggers.json
   ```

3. **Live reviewer smoke test:** runs `flow.py review <claude|codex>` against a seeded diff to verify CLI flags, snapshot isolation, and JSON schema parsing.
   ```sh
   python3 evals/run_eval.py --live-review claude
   ```

4. **Paired A/B trajectory benchmark (baseline vs. `triplepstack-flow`):** runs both arms in clean temporary git repositories (`--setting-sources project --strict-mcp-config`, with `--plugin-dir` + `Agent,Skill` tools loaded on the `triplepstack-flow` arm), grades against hidden tests and strict typechecks, and computes pass rate, latency, token, and USD cost deltas.
   ```sh
   python3 evals/run_eval.py --provider claude --suite repos --flow-mode full --task all --trials 1 --transcripts-dir evals/logs --out evals/results-ab.json
   ```

See [`BENCHMARK.md`](BENCHMARK.md) for recorded live empirical results.
