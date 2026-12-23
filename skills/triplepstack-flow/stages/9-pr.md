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
- For a visual change, follow `references/visual-proof.md` to capture the same steps before (via `flow worktree create visual-base --base <base>`) and after. Keep each video under 20 seconds and check it for private data. Use a screenshot if nothing moves.
- With several PRs, name the order, and point each one at the PR below it.
- Mention any test that was changed or removed, and why. Say so if the review or audit was left out.

With a ticket, name it in the title and the text, the way its tracker file says. Mention any criterion that was dropped.

Run `flow check pr`. Show the user the title, the text, the target branch and anything unproven. **Stop and wait.** After a yes, push and open it as a draft. Only the user merges.

## After opening the PR

1. **Ticket update:** offer once to add the PR link to the ticket or move its status, unless `ticket_updates` is `never`. Show the exact comment or status first.
2. **CI & review loop:** if CI checks fail or a human reviewer leaves comments, reproduce locally, fix with the same Stage 5 `flow run` proof discipline, and ask before pushing updates.
3. **Compound memory:** if this flow uncovered a non-obvious root cause, domain invariant, or security lesson worth keeping for future sessions, open `references/compound.md` and run `flow compound` to propose a short durable note for the user's approval.
