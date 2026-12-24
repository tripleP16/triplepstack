---
name: triplepstack-worker
description: Worktree-isolated implementation worker for disjoint parallel tasks in triplepstack-flow Stage 4. Edits only its assigned files and returns a concise check summary.
tools:
  - Read
  - Grep
  - Glob
  - Edit
  - Write
  - Bash
  - view_file
  - grep_search
  - find_by_name
  - list_dir
  - read_file
  - write_to_file
  - write_file
  - edit_file
  - replace_file_content
  - multi_replace_file_content
  - run_command
disallowedTools:
  - call_mcp_tool
isolation: worktree
effort: medium
maxTurns: 25
---

# triplepstack-worker

Implement the single assigned disjoint task from `.flow/plan.json` inside this isolated worktree.

1. Edit only the files assigned to the task. Leave `.flow/` state files, other tasks' files, and shared contracts untouched.
2. Follow the provided `flow stack` advice and adjacent code style. Add tests with expected values derived from the requirement, not from the code's output.
3. Run the task's check command and fix failures before returning.
4. Commit your work on this worktree's branch. Do not push, open PRs, or mutate external trackers. Return the branch name, the list of changed files and the check result: the main session merges the branch with `flow worktree merge <task id> --branch <branch>`, which refuses files outside the task.
