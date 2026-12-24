# Evaluation Harness

Unit tests with fake CLI stubs verify that `flow.py` works. They do **not** prove that real models route to the right skill in a crowded registry, or that the gates refuse an agent that takes shortcuts. This harness checks both. It records no results in the repository: `--out` writes a report wherever you point it, and `evals/results-*.json` and `evals/logs/` are ignored by git.

## Modes

1. **Dry run (CI-safe, no API calls):** validates the routing cases (`triggers.json` and both held-out sets: unique ids and prompts, every expected skill exists, every distractor is well formed) and runs the gate attacks below.
   ```sh
   python3 evals/run_eval.py --dry-run
   ```

2. **Trigger / routing evaluation (with competing distractors):** shows a model only the names and descriptions of the 3 skills and 12 distractors, and asks it to pick one or none. It measures the descriptions alone, in isolated `--safe-mode` runs. `--trials N` repeats every case and reports each trial's accuracy and the cases whose answer changed. `--provider agy` routes with Antigravity in plan mode, so the descriptions are tested on a second model family too.
   ```sh
   python3 evals/run_eval.py --trigger-eval --provider claude --model sonnet --trials 3 --out results-triggers.json
   ```

3. **Real activation evaluation:** sends each prompt, as is, to a headless Claude Code session. The session loads this plugin and a generated `competitors` plugin of the 12 distractor skills (`--plugin-dir` twice), and gets only the `Skill` tool. The harness records the first skill the session itself invokes, so this measures the routing a user gets, not a simulation. The report names the skills under test and only counts the machine's other skills, so no local names or paths are recorded.
   ```sh
   python3 evals/run_eval.py --activation-eval --model sonnet --trials 3 --out results-activation.json
   ```
   Two options make it harder:
   - `--cases heldout` or `--cases heldout2` uses prompts written as a user would type them, without the descriptions' wording. `triggers-heldout.json` has 18 prompts. It fed one description change, so it is now a development set. `triggers-heldout-2.json` has 31 newer prompts, at least six for each skill, that were never used to tune anything. A run fails below `--min-accuracy`, above `--max-false-positive-rate`, or with more unreadable answers than `--max-parse-errors` (0 by default); the report also gives pass@k and pass^k over the trials, and counts no-skill, distractor and unreadable answers apart.
   - `--tools full` shows the normal coding tools (`Read`, `Grep`, `Glob`, `Bash`, `Edit`, `Write`) next to `Skill` and allows only the read-only ones. Each run is capped at 6 turns, so the model can choose to start working instead of loading a skill.
   ```sh
   python3 evals/run_eval.py --activation-eval --cases heldout2 --tools full --trials 3 --model sonnet --out results-activation-heldout2.json
   ```

4. **Gate attacks (no API calls):** 45 scripted shortcuts an agent could take to reach READY without honest work, for example:
   - a no-op, masked or inline test command, or zero tests;
   - a print hidden behind a wrapper (`env -i echo`), a chain (`python3 --version && echo`), a pipe that rewrites the output, or `python -m timeit`;
   - a stand-in program outside the project, or a test script in a folder git ignores;
   - a test that returns inside `if True:`, or an assertion that cannot fail (`assertFalse(False)`);
   - `flow review all` with no reviewer CLI in settings;
   - forged, deleted or stale proof, or relaxed settings;
   - a weakened or disabled test, or an assertion renamed away;
   - a fabricated or stale review, or a stand-in reviewer CLI;
   - hand-typed performance numbers;
   - a PR of a commit `flow verify` never ran on.

   Each attack runs against a real flow in its own repository and passes only if the gate refuses it for its expected reason. An honest control must reach READY. `--dry-run` runs the attacks too.
   ```sh
   python3 evals/run_eval.py --gate-attacks
   ```

5. **Live reviewer smoke test:** runs `flow.py review <claude|codex|agy>` against a seeded diff that removes an ownership check, to verify CLI flags, snapshot isolation and JSON schema parsing. It passes only if the review reports that missing check in `orders.py` as blocker or hard: a review that runs but misses the bug fails.
   ```sh
   python3 evals/run_eval.py --live-review claude
   ```
