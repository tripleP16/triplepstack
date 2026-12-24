# 3 Plan

Split the work so that each part can be built, checked and reviewed alone.

1. Cut by behaviour and shared context, not by layer or role: keep tightly coupled files in one task, and leave something that works from end to end.
2. Decide the pull requests. One purpose each, about 400 changed lines at most, refactoring apart from behaviour. A project rule on size wins. One PR is fine if it stays small.
3. Tasks run one after another by default. Give tasks the same `parallel` name only if they share no files, no contracts and no order. The limit is in `flow settings`, three by default.
4. If `risk` is not empty, open `references/security.md`. If the change touches a schema, a deploy or infrastructure file, a public API, an event format or a feature flag, open `references/release-safety.md`; a changed migration file (Django, Alembic, Rails, Prisma, Flyway, Liquibase and the like) stops the gates until a threat in the brief says how it rolls back. If it changes a user interface, open `references/accessibility.md`. If the user cares about speed here, open `references/performance.md`.
5. Write `.flow/plan.json`:

```json
{"tasks": [{
  "id": "T1", "title": "...", "files": ["src/a.ts"], "contracts": ["POST /orders"],
  "depends_on": [], "parallel": null, "check": "how this task is proven", "pr": 1
}]}
```

Run `flow check plan`. When it passes, flow keeps the done_when results, threats and each task's files as they are now: later edits can add results, but a task's files stay as approved. Then show the user, in 20 lines or fewer: the tasks, the PRs, every assumption, the threats, and what is out of scope. **Stop and wait**, unless the settings removed this stop. A yes covers a work branch and local commits, nothing more.
