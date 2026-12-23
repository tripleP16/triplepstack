# Performance, when speed matters

No number, no claim.

1. **Plan:** agree on what is measured, on which data, and the target. Put it in the brief: `"performance": {"metric": "p95 ms", "data": "10k orders", "target": 200}`.
2. **Before:** measure on the old code, with realistic data and at least five runs. Use the median.
   `flow run --kind perf-before --value <number> -- <command>`
3. Find the slow part with a profiler or query plan before changing anything.
4. **After:** the same command, data and machine.
   `flow run --kind perf-after --value <number> -- <command>`
5. If the gain is smaller than the difference between runs, there is no gain. Take the change out.

Without a target, only avoid the usual traps: a query inside a loop, loading everything without a limit, and repeated work that could be done once.
