# Release safety

Open this when the change touches a database schema, a deploy or infrastructure file, a public API, a queue or event format, or a feature flag. During a deploy the old and the new code run at the same time, and a rollback runs the old code against whatever the new code wrote.

## In Plan, answer these in the brief

Write the answers into `threats` (with a task and a check each), so the audit can check them.

- **Mixed versions.** Can the old code run against the new schema, read the new messages, and call the new API? If not, split the change into releases.
- **Rollback.** What does rolling back mean here: a revert, a flag turned off, a down migration? Does it lose data written since the deploy?
- **Blast radius.** Who sees it first? A flag, a percentage rollout, one tenant, or everyone at once?
- **Signal.** Which metric, log or alert shows within minutes that it is broken?

## Schema and data changes: expand, migrate, contract

1. **Expand** (release 1): add new tables, columns or indexes, nullable or with a safe default. Write to both old and new places if the data moves.
2. **Migrate**: backfill in batches from a job, not inside the schema migration. Make it safe to rerun.
3. **Switch** (release 2): read from the new place. Keep writing both until the switch has held.
4. **Contract** (release 3): stop writing the old place, then drop it.

Each step is its own PR unless the user agrees otherwise. Stack flavors (`sql-migrations`, `rails`, `django`) list the statements that lock tables.

## Public contracts

- Add fields; never rename or remove them in one step. Deprecate first, and say when the old shape goes away.
- Consumers must ignore fields they do not know.
- A new required request field breaks old clients: make it optional with a default, or version the endpoint.

## Feature flags

- New behaviour that is risky or user-visible ships behind a flag that defaults to off, when the project has a flag system.
- Test both sides of the flag.
- The PR says how to turn it on, and when the flag gets removed.

## Proof

- Run the migration up and back down (or the documented recovery) on a scratch database with `flow run --kind migration -- <command>`. The proof gate asks for a passing `migration` run on the current code whenever a migration file changed. Good commands: `python manage.py makemigrations --check --dry-run` plus `migrate` and back on a scratch database, `alembic upgrade head && alembic downgrade -1`, `bin/rails db:migrate db:rollback` against a throwaway database, `squawk` on the new SQL. When no scratch database or linter exists here, put `migration_check_reason` in brief.json; `flow check pr` then tells the user.
- Run the tests against the migrated schema with the old code when the plan claims mixed versions work.
- Agents never deploy, apply infrastructure, or run migrations against shared environments. Say in the PR what a human must run, and in what order.
