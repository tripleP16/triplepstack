# Performance, when speed matters

No number, no claim.

1. **Plan:** agree on what is measured, on which data, and the target. Put it in the brief: `"performance": {"metric": "p95 ms", "data": "10k orders", "target": 200}`. Add `"higher_is_better": true` for throughput.
2. Find the slow part with a profiler or query plan before changing anything.
3. **Measure, once the change is in:** `flow perf --metric '<regex>' --runs 5 -- <benchmark command>`. flow takes this change's source edits out, runs the benchmark five times, puts the edits back, runs it five times more, and reads the number from each output with the regex (its first group, such as `'p95: ([0-9.]+) ms'`). It records the medians as perf-before and perf-after, with the spread of each side. Use realistic data and the same machine; keep the benchmark itself out of the source edits, or it is taken out too.
4. If the gain is not larger than the spread between runs, the gate says it may be noise: run more `--runs`, or take the change out.
5. Only when the benchmark cannot run on the old code (it needs this change to exist): measure by hand with `flow run --kind perf-before --value <number> -- <command>` on the old code and `--kind perf-after` on the new. The value must be a number the output printed. Single runs prove little, so the gate also needs `"single_run_reason"` in the brief's `performance` saying why `flow perf` could not run, and `flow check` tells the user these were single runs.

Without a target, only avoid the usual traps: a query inside a loop, loading everything without a limit, and repeated work that could be done once.
