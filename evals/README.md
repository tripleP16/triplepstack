# Empirical Agent Evaluation Harness

Unit tests with fake CLI stubs verify that `flow.py` works—they do **not** prove that real LLMs route to the right skill in a crowded registry, follow `triplepstack-flow` cleanly with isolated subagents, or beat an unassisted baseline on realistic multi-file polyglot repos.

## Benchmark Suites

- **`--suite repos` (default for A/B):** 5 realistic multi-file, polyglot repositories under `evals/repos/` (Python + strict TypeScript 7 / Node 24) with interconnected modules, passing baseline test suites, strict typechecks (`tsc --noEmit`), and hidden regression/security/concurrency verifiers:
  1. `py-billing-subscription-engine` (Python, 9 files): multi-tenant invoice isolation, exact `Decimal` proration, coupon stacking/expiry, and concurrent idempotent webhook payments.
  2. `ts-rbac-document-vault` (TypeScript strict, 9 files): path canonicalization & prefix-collision defense, recursive folder revocation + share-link invalidation, and tenant-isolated batch export.
  3. `py-job-queue-scheduler` (Python, 8 files): monotonic fencing tokens for lease-expiry split-brain, atomic concurrent job claiming, dead-letter routing, and delayed-job starvation.
  4. `ts-event-sourced-inventory` (TypeScript strict, 8 files): atomic multi-SKU reservation rollback, automatic TTL expiry reclamation, optimistic concurrency (`expectedVersion`), and idempotent cancellation/fulfillment.
  5. `py-webhook-gateway-security` (Python, 7 files): SSRF-safe outbound URLs (schemes, credentials, private and rebinding addresses), HMAC verification across key rotation, and secret redaction in delivery logs.
- **`--suite smoke`:** 10 lightweight inline Python fixtures under `evals/tasks/` for fast CI regression checks.

## Modes

1. **Dry-run fixture & trigger check (CI-safe, no API calls):** verifies all 5 polyglot repos and all 10 smoke fixtures pass their baseline tests, fail hidden verification initially, and pass hidden verification + typechecks with their reference fix without weakening tests; validates [`triggers.json`](triggers.json) (39 cases, 10 of them near-neighbour prompts, against 12 competing distractor skills).
   ```sh
   python3 evals/run_eval.py --dry-run
   ```

2. **Trigger / routing evaluation (with competing distractors):** shows a model only the names and descriptions of the 3 skills and the 12 distractors, and asks it to pick one or none. It measures the descriptions alone, in isolated `--safe-mode` runs. `--trials N` repeats every case and reports each trial's accuracy and the cases whose answer changed.
   ```sh
   python3 evals/run_eval.py --trigger-eval --provider claude --model sonnet --trials 3 --out evals/results-triggers.json
   ```
   `--provider agy` routes with Antigravity in plan mode, so the descriptions are tested on a second model family too.

3. **Real activation evaluation:** sends each prompt, as is, to a headless Claude Code session with this plugin and a generated `competitors` plugin of the 12 distractor skills loaded (`--plugin-dir` twice), and only the `Skill` tool. It records the first skill the harness itself invokes, so this is the routing a user gets, not a simulation. The report lists the skills under test and only counts the machine's other skills, so no local names or paths are recorded.
   ```sh
   python3 evals/run_eval.py --activation-eval --model sonnet --trials 3 --out evals/results-activation.json
   ```
   Two options make it harder. `--cases heldout` uses `triggers-heldout.json`: 18 prompts written after the descriptions were settled, as a user would type them and without the descriptions' wording, never used to tune anything. `--tools full` shows the normal coding tools (`Read`, `Grep`, `Glob`, `Bash`, `Edit`, `Write`) next to `Skill`, allows only the read-only ones, and caps each run at 6 turns, so the model can choose to just start working instead of loading a skill.
   ```sh
   python3 evals/run_eval.py --activation-eval --cases heldout --tools full --out evals/results-activation-heldout.json
   ```
   The first held-out set fed one description change on 2026-12-24 (its two misses, a review-only and a plan-only request), so it is now a development set. `--cases heldout2` uses `triggers-heldout-2.json`: 20 newer prompts written after that change, never used to tune anything, with an Azure Boards link, an incident, an advisory, two review-only and two plan-only requests, and boundary cases that should load nothing.
   ```sh
   python3 evals/run_eval.py --activation-eval --cases heldout2 --tools full --trials 3 --model sonnet --out evals/results-activation-heldout2.json
   ```

4. **Gate attacks (no API calls):** 35 scripted shortcuts an agent could take to get READY without honest work (a no-op or masked test command, zero tests, forged or deleted proof, stale proof, relaxed settings, a downgraded brief, a silent restart, a break in a test file, a weakened test, a fabricated or stale review, a PR without its review, an inline or settings-overriding test command, a repro or break run with another command, a `flow mutate` told to run another command, a disabled test body, state copied into a checkout flow never started in, an edit after the review, an audit citing a note or an image already on main, a commit that differs from the proof (`flow verify`), a base branch moved onto the work, a `flow mutate --max` below the setting, a configured check left out at start, inline code behind clustered flags (`python -Bc`), an assertion renamed away, an empty screenshot, a stand-in reviewer CLI on PATH, an e2e run that only greps, hand-typed performance numbers, and a PR of a commit `flow verify` never ran on). Each runs against a real flow in its own repository and passes only if the gate refuses it for its expected reason; an honest control must reach READY. `--dry-run` runs it too.
   ```sh
   python3 evals/run_eval.py --gate-attacks --out evals/results-attacks.json
   ```

5. **Live reviewer smoke test:** runs `flow.py review <claude|codex>` against a seeded diff to verify CLI flags, snapshot isolation, and JSON schema parsing.
   ```sh
   python3 evals/run_eval.py --live-review claude
   ```

6. **Paired A/B trajectory benchmark (baseline vs. `triplepstack-flow`):** runs both arms in clean temporary git repositories (`--setting-sources project --strict-mcp-config`, with `--plugin-dir` + `Agent,Skill` tools loaded on the `triplepstack-flow` arm), grades against hidden tests and strict typechecks, and computes pass rate, latency, token, and USD cost deltas.
   ```sh
   python3 evals/run_eval.py --provider claude --suite repos --flow-mode full --task all --trials 1 --transcripts-dir evals/logs --out evals/results-ab.json
   ```
   `--arms` picks the arms: `baseline` (the task alone), `structured` (the same discipline asked for in words, with no plugin: tests first, full suite and type checker, no weakened tests, a self-review of the diff), `triplepstack-flow` (the skill named in the prompt) and `flow-unprompted` (the plugin loaded and never named, so it measures activation and delivery together). Every arm is compared with the baseline, and the flow arms with the structured one too. `--prompt-style symptom` replaces each task's full spec with the terse report a user would file (`symptom_prompt` in each `task.json`: no function names, no list of edge cases), which is where single-shot runs miss requirements. The grader commits each finished run and reruns `flow verify --clean-copy` on it (`verified_rate`), and transcripts are saved with local folders taken out.
   ```sh
   python3 evals/run_eval.py --provider claude --model sonnet --suite repos --arms baseline,structured,triplepstack-flow --prompt-style symptom --trials 3 --transcripts-dir evals/logs/ab --out evals/results-ab-symptom.json
   ```

7. **Skill trajectories for greenfield and migration:** a headless Claude Code session with the plugin gets a request as a user would type it, in a small project with planted items: a legacy shop with 6 business rules, a bug and 2 security problems for migration (`evals/skills/migration`), napkin notes with 6 must-have flows and 2 out-of-scope ones for greenfield (`evals/skills/greenfield`). The grade is the skill's own `check` command, how many planted items its saved state names (each where the key says it lives), and, for greenfield, whether an out-of-scope item became a story.
   ```sh
   python3 evals/run_eval.py --skill-eval greenfield,migration --trials 3 --model sonnet --transcripts-dir evals/logs/skills --out evals/results-skills.json
   ```

See [`BENCHMARK.md`](BENCHMARK.md) for recorded live empirical results.
