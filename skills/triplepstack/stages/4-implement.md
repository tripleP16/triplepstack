# 4 Implement

**Who builds:** one agent, task by task. For tasks that share a `parallel` name, start one helper per task if your tool has them, each in its own worktree. Give each helper the task, its files, its contracts and its check, and nothing else. You merge and rerun the checks. Without helpers, do the tasks in order.

For each task, or for the whole change if there is no plan:

1. Reuse what Explore found. Copy the style of the code next to it, and use only what the versions in `flow stack` allow. If the old style there is an antipattern, do it right in the new code and leave the old code alone.
2. Write the simplest thing that meets the task. Ask before adding a dependency.
3. For a bug, the failing `repro` comes first, then the cause, then the smallest fix.
4. Add tests for new logic. Take expected values from the request or a worked example, never from the code's own output.
5. Run the checks nearest to the change, then commit if the plan was approved.

If the plan turns out to be wrong, stop and tell the user what changed.
