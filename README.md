# MigrationLint

MigrationLint is a static linter for PostgreSQL migrations. It detects potentially unsafe schema changes and suggests safer alternatives.

## Usage

Check a plain SQL file:

```bash
pgmlint lint examples/bad.sql
```

Check Alembic migrations:

```bash
pgmlint alembic
```

MigrationLint generates SQL using Alembic offline mode and analyzes it without connecting to a database or executing migrations.

## Rules

| ID | What it detects | Safer alternative |
|---|---|---|
| MIG001 | `CREATE INDEX` without `CONCURRENTLY` | Use `CREATE INDEX CONCURRENTLY` (inside Alembic `autocommit_block()`). |
| MIG002 | Adding a column with a volatile `DEFAULT` | Add the column without a default, then backfill it in batches and set the default separately. |
| MIG003 | `ALTER COLUMN SET NOT NULL` | Add a `CHECK ... NOT VALID` constraint, validate it, then set `NOT NULL`. |
| MIG004 | Adding a foreign key without `NOT VALID` | Add the foreign key using `NOT VALID`, then run `VALIDATE CONSTRAINT`. |
| MIG005 | Adding a `CHECK` constraint without `NOT VALID` | Add it using `NOT VALID`, then validate it separately. |
| MIG006 | Potentially expensive column type changes | Use an expand-and-contract migration with a new column and batched data migration when necessary. |
| MIG007 | Adding a `UNIQUE` or `PRIMARY KEY` constraint | Build a unique index concurrently and attach it as a constraint where supported. |
| MIG008 | Dropping a column | Use an expand-and-contract approach: stop using the column first, then drop it in a later migration. |
| MIG009 | Renaming a table or column | Use an expand-and-contract migration to maintain compatibility with application versions during deployment. |

## Configuration

MigrationLint supports configuration in `pyproject.toml`.

Disable selected rules:

```toml
[tool.pgmlint]
disable = ["MIG001", "MIG009"]
```

Disabled rules are skipped during analysis.

## Suppressing rules

You can suppress individual findings when a migration intentionally uses an operation flagged by a rule.

### SQL files

Add a suppression comment on the line immediately above the SQL statement:

```sql
-- pgmlint: disable=MIG001
CREATE INDEX idx_users_email ON users (email);
```

### Alembic migrations

Use a Python comment on the line immediately above the operation:

```python
# pgmlint: disable=MIG001
op.create_index("idx_users_email", "users", ["email"])
```

Suppressions should be used sparingly and only when the operation has been reviewed.

## Known limitations

- **MIG006 may report false positives.** Some column type changes are safe or inexpensive, but the static analysis cannot determine every case from SQL alone.
- **Alembic mode does not report exact SQL line numbers.** Findings identify the migration file, but generated SQL is not currently mapped back to individual Python source lines.
- MigrationLint performs static analysis. It does not execute migrations or measure actual locks, table sizes, or migration duration.
- The safety of some operations depends on the PostgreSQL version, table structure, data, and deployment strategy.

## Development status

MigrationLint is an early-stage project. It currently supports SQL analysis with `pglast`, nine detection rules, Alembic offline SQL generation, configuration, and rule suppressions.

Tests are written with `pytest`; code quality is checked with Ruff.

## pre-commit

Add to your project's `.pre-commit-config.yaml`:

```yaml
repos:
  - repo: https://github.com/adsetsuko0/pg-migration-lint
    rev: v0.1.0
    hooks:
      - id: pgmlint
```