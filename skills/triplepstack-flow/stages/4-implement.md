# 4 Implement

**Who builds:** run sequential tasks in the main session so shared context is not paid for twice. Only spawn worktree-isolated `triplepstack-worker` subagents (one per task) for tasks sharing a `parallel` group with disjoint files and contracts. Give each worker only its task from `.flow/plan.json`, `.flow/brief.json`, its files, its contracts, the relevant `flow stack` advice, and its check command. When managing worktrees manually, use `flow worktree create|merge|clean`, then rerun checks yourself. Without subagents, run every task in order.

For each task, or for the whole change if there is no plan:

1. Reuse what Explore found. Copy the style of the code next to it, and use only what the versions in `flow stack` allow. If the old style there is an antipattern, do it right in the new code and leave the old code alone.
2. Write the simplest thing that meets the task. Ask before adding a dependency.
3. For a bug, the failing `repro` comes first, then the cause, then the smallest fix.
4. Add tests for new logic. Take expected values from the request or a worked example, never from the code's own output.
5. Run the checks nearest to the change, then commit if the plan was approved.

If the plan turns out to be wrong, stop and tell the user what changed.
