# 4 Implement

**Who builds:** run sequential tasks in the main session so shared context is not paid for twice. Only spawn worktree-isolated `triplepstack:triplepstack-worker` subagents (`triplepstack-worker` when installed with `flow install-agents`; one per task) for tasks sharing a `parallel` group with disjoint files and contracts. Give each worker only its task from `.flow/plan.json`, `.flow/brief.json`, its files, its contracts, the relevant `flow stack` advice, and its check command. When managing worktrees manually, use `flow worktree create|merge|clean`; `merge` refuses files outside the task's `files` as the user approved them (the copy taken when `flow check plan` passed: adding files or tasks to `plan.json` later widens nothing), and a name that matches no approved task, unless the user agrees to `--allow-outside`. A worker the harness isolated on its own branch is merged with `flow worktree merge <task id> --branch <its branch>`, never with a plain `git merge`; `flow check` names any changed file no task lists. Rerun checks yourself after merging. Claude Code isolates a worker in its own worktree and enforces its tool list; Antigravity enforces the tool list but not the worktree, and Codex enforces neither, so there create the worktree with `flow worktree create <task>` and tell the worker to work only inside it. Without subagents, run every task in order.

For each task, or for the whole change if there is no plan:

1. Reuse what Explore found. Copy the style of the code next to it, and use only what the versions in `flow stack` allow. If the old style there is an antipattern, do it right in the new code and leave the old code alone.
2. Write the simplest thing that meets the task. Ask before adding a dependency.
3. For a bug, the failing test comes first, then the cause, then the smallest fix.
4. Add tests for new logic. Take expected values from the request or a worked example, never from the code's own output.
5. Run the checks nearest to the change, then commit if the plan was approved.

If the plan turns out to be wrong, stop and tell the user what changed.
