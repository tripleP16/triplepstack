# 9 PR

Write for a busy person who has two minutes. Open the host flavor that `flow detect` named.

Write `.flow/pr.md`, or `pr-1.md`, `pr-2.md` for several. 200 words at most unless `flow settings` says otherwise:

```markdown
## What changed
What a user or developer sees now, against before.

## Why
The problem, in a line or two.

## Proof
- What was run and what it showed
- Before and after, if it is visual

## Risk
What could break, and how to undo it.
```

- Use the project's own template instead if there is one.
- Add one diagram only if a flow or structure changed. Leave out file lists, praise and anything the diff already shows.
- For a visual change, record the same steps before (on the base branch, in a separate worktree) and after. Keep each video under 20 seconds and check it for private data. Use a screenshot if nothing moves.
- With several PRs, name the order, and point each one at the PR below it.
- Mention any test that was changed or removed, and why. Say so if the review or audit was left out.

With a ticket, name it in the title and the text, the way its tracker file says. Mention any criterion that was dropped.

Run `flow check pr`. Show the user the title, the text, the target branch and anything unproven. **Stop and wait.** After a yes, push and open it as a draft. Merging is always the user's job.

Then offer once to add the PR link to the ticket or move its status, unless `ticket_updates` is `never`. Show the exact comment or status first.
