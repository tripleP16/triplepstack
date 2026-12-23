# 4 Implement

**Who builds:** isolate each task so exploration noise does not pollute implementation. Whenever your tool supports subagents, run each planned task in a fresh subagent (each in its own worktree for tasks sharing a `parallel` name). Give each subagent only: the task from `.flow/plan.json`, `.flow/brief.json`, its files, its contracts, the relevant `flow stack` advice, and its check command. You merge and rerun the checks. Without subagents, do the tasks in order.

For each task, or for the whole change if there is no plan:

1. Reuse what Explore found. Copy the style of the code next to it, and use only what the versions in `flow stack` allow. If the old style there is an antipattern, do it right in the new code and leave the old code alone.
2. Write the simplest thing that meets the task. Ask before adding a dependency.
3. For a bug, the failing `repro` comes first, then the cause, then the smallest fix.
4. Add tests for new logic. Take expected values from the request or a worked example, never from the code's own output.
5. Run the checks nearest to the change, then commit if the plan was approved.

If the plan turns out to be wrong, stop and tell the user what changed.
