# MigrationLint
![CI](https://github.com/adsetsuko0/pg-migration-lint/actions/workflows/ci.yml/badge.svg)


**A static linter for potentially unsafe PostgreSQL migrations.**

MigrationLint analyzes PostgreSQL SQL migrations and detects operations that may cause long locks, table rewrites, or application compatibility problems.

It supports plain SQL files and Alembic migrations through offline SQL generation.

MigrationLint does not connect to a database or execute migrations.

## Features

- Detect potentially unsafe PostgreSQL schema changes.
- Analyze individual SQL files or entire directories.
- Analyze Alembic migrations in offline mode.
- Explain why an operation may be dangerous.
- Suggest safer migration alternatives.
- Suppress individual rules.
- Configure disabled rules in `pyproject.toml`.
- Export reports as text, JSON, SARIF, and GitHub Actions annotations.
- Integrate with pre-commit and GitHub Actions.

## Usage

### Lint SQL files

```bash
pgmlint lint examples/bad.sql
```

Analyze all SQL files in a directory:

```bash
pgmlint lint examples
```

### Lint Alembic migrations

```bash
pgmlint alembic
```

Specify a revision range:

```bash
pgmlint alembic --range base:head
```

MigrationLint generates SQL using Alembic offline mode and analyzes it without connecting to a database or executing migrations.

## Rules

MigrationLint currently provides 10 detection rules.

| ID | Severity | What it detects | Safer alternative |
|---|---|---|---|
| MIG001 | error | `CREATE INDEX` without `CONCURRENTLY` | Use `CREATE INDEX CONCURRENTLY` inside an Alembic `autocommit_block()`. |
| MIG002 | error | Adding a column with a volatile `DEFAULT` | Add the column without a default, backfill in batches, then set the default separately. |
| MIG003 | error | `ALTER COLUMN SET NOT NULL` | Add a `CHECK ... NOT VALID` constraint, validate it, then set `NOT NULL`. |
| MIG004 | error | Adding a foreign key without `NOT VALID` | Add the foreign key using `NOT VALID`, then run `VALIDATE CONSTRAINT`. |
| MIG005 | error | Adding a `CHECK` constraint without `NOT VALID` | Add it using `NOT VALID`, then validate it separately. |
| MIG006 | warning | Potentially expensive column type changes | Consider an expand-and-contract migration with a new column and batched data migration. |
| MIG007 | error | Adding a `UNIQUE` or `PRIMARY KEY` constraint directly | Build a unique index concurrently and attach it as a constraint where supported. |
| MIG008 | warning | Dropping a column | Stop using the column first, then drop it in a later migration. |
| MIG009 | warning | Renaming a table or column | Use an expand-and-contract migration to maintain application compatibility. |
| MIG010 | warning | Missing `lock_timeout` | Set a reasonable `lock_timeout` at the beginning of the migration. |

The severity indicates the default classification of a finding, not a guarantee that an operation will cause an outage. Review findings in the context of your PostgreSQL version, schema, workload, and deployment strategy.

## Output formats

MigrationLint supports four output formats:

| Format | Description |
|---|---|
| `text` | Human-readable terminal output |
| `json` | Machine-readable JSON |
| `sarif` | SARIF 2.1.0 report for code scanning |
| `github` | GitHub Actions workflow annotations |

Examples:

```bash
pgmlint lint examples/bad.sql --format text
pgmlint lint examples/bad.sql --format json
pgmlint lint examples/bad.sql --format sarif
pgmlint lint examples/bad.sql --format github
```

Save a report to a file:

```bash
pgmlint lint examples/bad.sql --format sarif --output results.sarif
```

### Exit codes and `--fail-on`

Control when MigrationLint exits with code `1`:

```bash
pgmlint lint examples --fail-on error
pgmlint lint examples --fail-on warning
pgmlint lint examples --fail-on never
```

| Value | Behavior |
|---|---|
| `error` | Exit with code 1 if at least one error is found. |
| `warning` | Exit with code 1 if any finding is found, including warnings. |
| `never` | Always exit with code 0, regardless of findings. |

The default is `--fail-on error`.

## Configuration

Configure MigrationLint in `pyproject.toml`:

```toml
[tool.pgmlint]
disable = ["MIG001", "MIG009"]
```

Disabled rules are skipped during analysis.

## Suppressing rules

You can suppress individual findings when an operation has been reviewed and is intentionally used.

### SQL files

Add a comment immediately above the SQL statement:

```sql
-- pgmlint: disable=MIG001
CREATE INDEX idx_users_email ON users (email);
```

### Alembic migrations

Add a Python comment immediately above the operation:

```python
# pgmlint: disable=MIG001
op.create_index("idx_users_email", "users", ["email"])
```

Suppressions should be used sparingly and only when the operation has been reviewed.

## pre-commit

Add MigrationLint to your `.pre-commit-config.yaml`:

```yaml
repos:
  - repo: https://github.com/adsetsuko0/pg-migration-lint
    rev: v0.1.0
    hooks:
      - id: pgmlint
```

The SQL hook checks `.sql` files before each commit.

To test the hook locally:

```bash
pre-commit try-repo . pgmlint --files examples/bad.sql
```

### Alembic pre-commit hook

The repository also provides `pgmlint-alembic` for checking Alembic migrations:

```yaml
repos:
  - repo: https://github.com/adsetsuko0/pg-migration-lint
    rev: v0.1.0
    hooks:
      - id: pgmlint-alembic
```

This hook uses the system environment. Make sure `pgmlint`, Alembic, and the project's migration dependencies are installed and available in that environment.

## GitHub Actions

MigrationLint provides a composite GitHub Action.

Add the following step to your workflow:

```yaml
- uses: actions/checkout@v4

- name: Lint PostgreSQL migrations
  uses: adsetsuko0/pg-migration-lint@main
  with:
    paths: "migrations/"
    format: "github"
    fail-on: "error"
```

The `paths` input accepts space-separated SQL files or directories.

### SARIF and GitHub Code Scanning

Generate a SARIF report and upload it to GitHub Code Scanning:

```yaml
name: Migration lint

on:
  pull_request:

permissions:
  contents: read
  security-events: write

jobs:
  lint:
    runs-on: ubuntu-latest

    steps:
      - uses: actions/checkout@v4

      - name: Generate SARIF report
        uses: adsetsuko0/pg-migration-lint@main
        with:
          paths: "migrations/"
          format: "sarif"
          output: "results.sarif"
          fail-on: "never"

      - name: Upload SARIF
        uses: github/codeql-action/upload-sarif@v3
        with:
          sarif_file: results.sarif
```

Using `fail-on: never` allows the SARIF upload step to run even when findings are present. The report still contains the detected issues.

## Known limitations

- **Static analysis only.** MigrationLint does not connect to PostgreSQL, execute migrations, measure actual lock duration, or inspect table sizes.
- **MIG006 may produce false positives.** Some column type changes are safe or inexpensive, but the static analyzer cannot determine every case from SQL alone.
- **Alembic source line numbers are unavailable.** Findings identify the migration file, but generated SQL is not currently mapped back to exact Python source lines.
- **Full Alembic history analysis.** The default `base:head` range analyzes the complete migration history, which may take longer in projects with many revisions.
- **Context matters.** The safety of an operation depends on PostgreSQL version, table structure, data, workload, and deployment strategy.

## Development

Set up the project:

```bash
uv sync
```

Run tests:

```bash
uv run pytest -v
```

Run Ruff:

```bash
uv run ruff check .
```

## License

See the repository for license information.