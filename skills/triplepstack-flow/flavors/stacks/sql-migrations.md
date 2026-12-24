---
checked: 2026-12
news: https://www.postgresql.org/docs/current/release.html
match:
  - alembic.ini
  - flyway.conf
  - liquibase.properties
  - prisma/schema.prisma
  - drizzle.config.ts
  - knexfile.js
  - "**/migrations/*.sql"
---
# Database migrations

Checked against PostgreSQL 18 and MySQL 8.4 behaviour.

Read references/release-safety.md before planning a schema change: old and new code run side by side during a deploy.

## Check with
Run the migration up, then down (or the rollback the project uses), on a scratch database, and run the tests against the migrated schema. `squawk` lints PostgreSQL migrations if the project has it.

## Avoid, and do this instead
- **Renaming or dropping a column in the same release as the code that stops using it.** Old instances still read it during the deploy. Expand first (add the new column, write both), migrate the data, switch reads, and drop it in a later release.
- **`ALTER TABLE ... ADD COLUMN ... NOT NULL` without a default** on a table with rows. It fails or rewrites the table. Add it nullable, backfill, then add the constraint.
- **`CREATE INDEX` without `CONCURRENTLY` on PostgreSQL** (or the online option on MySQL). It blocks writes for the whole build.
- **A foreign key or check constraint that validates every row at once.** Add it `NOT VALID`, then `VALIDATE CONSTRAINT` in a separate step.
- **Changing a column's type in place.** It rewrites the table under a lock. Add a new column and migrate.
- **A data backfill inside the schema migration.** Run it in batches from a job, so the migration stays short and retryable.
- **A migration with no way back.** Write the down step, or say in the PR why it is one-way and how to recover.
