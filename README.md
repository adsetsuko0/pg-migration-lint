# pg-migration-lint

![CI](https://github.com/adsetsuko0/pg-migration-lint/actions/workflows/ci.yml/badge.svg)
[![PyPI](https://img.shields.io/pypi/v/pg-migration-lint)](https://pypi.org/project/pg-migration-lint/)
![Python](https://img.shields.io/pypi/pyversions/pg-migration-lint)
![License](https://img.shields.io/github/license/adsetsuko0/pg-migration-lint)

Static analyzer that detects **unsafe PostgreSQL migrations** before they reach production.

A plain `CREATE INDEX` or `SET NOT NULL` on a large table takes a lock that blocks queries
for minutes. It looks harmless in review and on a small dev database, then takes production
down. `pgmlint` catches these operations in CI or pre-commit and tells you **what will be
locked, why it hurts, and how to rewrite it safely**.


## Features

- Parses SQL with PostgreSQL's real parser ([pglast](https://github.com/lelit/pglast)), not regexes
- 11 rules, each with an explanation and a safe rewrite
- Alembic support: runs Alembic in offline mode (no database needed) and maps findings back to migration files
- Output formats for CI: human-readable text, JSON, SARIF (GitHub Code Scanning), GitHub annotations
- Error / warning severity and a configurable exit code
- Inline suppression and `pyproject.toml` configuration
- pre-commit hooks and a GitHub Action
- Dynamic mode: run a migration in a disposable PostgreSQL container and measure real lock waits via pg_locks

## Installation

```bash
pip install pg-migration-lint
# or
uv tool install pg-migration-lint
```

Requires Python 3.11+. The command is `pgmlint`.


For dynamic mode (needs Docker):

```bash
pip install "pg-migration-lint[dynamic]"
```

## Quick start

Lint SQL files or whole directories:

```bash
pgmlint lint migrations/001_add_index.sql
pgmlint lint migrations/
```

Example output:

```text
examples/bad.sql:1  MIG001 CREATE INDEX without CONCURRENTLY (error)
    SQL: CREATE INDEX idx_users_email ON users (email);
    Why: Takes a SHARE lock: all writes (INSERT/UPDATE/DELETE) to the table are blocked
         for the whole index build. Duration grows with table size.
    Fix: Use CREATE INDEX CONCURRENTLY. In Alembic run it inside
         op.get_context().autocommit_block() since it cannot run in a transaction.

3 error(s), 1 warning(s)
```

Read about any rule from the terminal:

```bash
pgmlint explain MIG004
```

## Alembic

```bash
pgmlint alembic                          # whole history: base:head
pgmlint alembic --range abc123:head      # only new revisions
pgmlint alembic -c path/to/alembic.ini
```

`pgmlint alembic` runs `alembic upgrade <range> --sql` (offline mode, **no database
connection**), splits the generated SQL by revision, lints each part and reports the
migration file it came from.


`--range A:B` lints only the revisions **after** `A` up to `B` (the start revision itself is
excluded, like in Alembic). Use the last revision already deployed to production as `A`:

```bash
alembic history                                # find the revision id
pgmlint alembic --range 2407c5362353:head      # lint only newer migrations
```

If the range contains no new revisions, `pgmlint` reports "No problems found".

Notes:

- Install `pg-migration-lint` in the **same environment as your project**, so Alembic and
  your `env.py` imports resolve.
- On an existing project, lint only new revisions with `--range <last-deployed-revision>:head`.
  Linting the whole history reports every old migration.
- Findings in Alembic mode point to the migration file, not to a line inside it, because
  the SQL is generated.

### Writing safe Alembic migrations

`CREATE INDEX CONCURRENTLY` cannot run inside a transaction:

```python
def upgrade() -> None:
    op.execute("SET lock_timeout = '5s'")
    with op.get_context().autocommit_block():
        op.create_index(
            "idx_users_email", "users", ["email"], postgresql_concurrently=True
        )
```

## Dynamic mode: measure real lock waits

Static rules tell you what is *risky*. `pgmlint measure` shows what actually *happens*: it
runs the migration on a real PostgreSQL (a throw-away Docker container), hammers the table
with lock probes and reports how long reads and writes were blocked.

```bash
pip install "pg-migration-lint[dynamic]"
pgmlint measure migration.sql --setup setup.sql --table users
pgmlint measure --range 2407c5362353:head --setup schema_at_start.sql --table users
```

Example: a plain `CREATE INDEX` on a table with 2 million rows.

```text
Statements
     4.66s  CREATE INDEX idx_users_email ON users (email);

Heavy locks held by the migration
  users: ShareLock, ~4.66s (blocks writes)

Impact on users
  Writes: longest wait 4650 ms
  Reads: longest wait 9 ms
```

The same index built with `CREATE INDEX CONCURRENTLY`:

```text
Impact on users
  Writes: longest wait 29 ms
  Reads: longest wait 32 ms
```

How it works: one probe repeatedly takes a `ROW EXCLUSIVE` lock (what `INSERT/UPDATE/DELETE`
need), another takes `ACCESS SHARE` (what `SELECT` needs), and a sampler reads `pg_locks`
for the migration session every 20 ms. Statements run one by one, so
`CREATE INDEX CONCURRENTLY` works.

Options:

| Option | Meaning |
|---|---|
| `--setup FILE` | SQL that creates and seeds the schema before the migration |
| `--table NAME` | Table to probe (must exist before the migration) |
| `--range A:B` | Take the migration from Alembic instead of a SQL file |
| `--dsn URL` | Use your own database instead of Docker (asks for confirmation) |
| `--image NAME` | Docker image, default `postgres:16` |
| `--max-wait SEC` | Exit code 1 if a probe waits longer, default 1 s |

Requires Docker, unless you pass `--dsn`. Use a throw-away database with `--dsn`: the setup
script and the migration are executed on it.

Limitations: only the table passed to `--table` is probed; locks shorter than ~20 ms may be
missed; timings depend on data volume and hardware, so treat them as an estimate, not a
guarantee.

## Rules

| ID | Severity | Detects | Safe alternative |
|---|---|---|---|
| [MIG001](docs/rules/MIG001.md) | error | `CREATE INDEX` without `CONCURRENTLY` | `CREATE INDEX CONCURRENTLY` |
| [MIG002](docs/rules/MIG002.md) | error | `ADD COLUMN` with a volatile `DEFAULT` (table rewrite) | nullable column, batched backfill, then `SET DEFAULT` |
| [MIG003](docs/rules/MIG003.md) | error | `ALTER COLUMN SET NOT NULL` | `CHECK ... NOT VALID`, `VALIDATE CONSTRAINT`, then `SET NOT NULL` |
| [MIG004](docs/rules/MIG004.md) | error | `ADD FOREIGN KEY` without `NOT VALID` | `NOT VALID`, then `VALIDATE CONSTRAINT` |
| [MIG005](docs/rules/MIG005.md) | error | `ADD CHECK` without `NOT VALID` | `NOT VALID`, then `VALIDATE CONSTRAINT` |
| [MIG006](docs/rules/MIG006.md) | warning | `ALTER COLUMN TYPE` | new column, backfill, switch over, drop old |
| [MIG007](docs/rules/MIG007.md) | error | `ADD UNIQUE` / `PRIMARY KEY` building an index under lock | `CREATE UNIQUE INDEX CONCURRENTLY`, then `ADD CONSTRAINT ... USING INDEX` |
| [MIG008](docs/rules/MIG008.md) | warning | `DROP COLUMN` | expand/contract across releases |
| [MIG009](docs/rules/MIG009.md) | warning | `RENAME COLUMN` / `RENAME TABLE` | expand/contract across releases |
| [MIG010](docs/rules/MIG010.md) | warning | no `SET lock_timeout` in a file with risky operations | `SET lock_timeout = '5s'` |
| [MIG011](docs/rules/MIG011.md) | error | `REINDEX` without `CONCURRENTLY` | `REINDEX INDEX CONCURRENTLY` on PostgreSQL 12+ |

A note on `ADD COLUMN ... DEFAULT`: since PostgreSQL 11, adding a column with a **constant**
default is instant. Only volatile defaults (`random()`, `gen_random_uuid()`, ...) rewrite the
table, so `pgmlint` flags only those. `now()` is stable and is not flagged.

## Output formats and exit codes

```bash
pgmlint lint migrations/ --format text      # default
pgmlint lint migrations/ --format json
pgmlint lint migrations/ --format sarif --output results.sarif
pgmlint lint migrations/ --format github    # GitHub Actions annotations
```

`--fail-on` controls the exit code:

| Value | Exit code 1 when |
|---|---|
| `error` (default) | at least one error |
| `warning` | any finding |
| `never` | never (reports only) |

Exit code 2 means a tool error (for example, Alembic failed to run).

## Configuration

In `pyproject.toml`:

```toml
[tool.pgmlint]
disable = ["MIG009"]
```

## Suppressing rules

**SQL files:** put a comment on the line directly above the statement.

```sql
-- pgmlint: disable=MIG001
CREATE INDEX idx_small ON tiny_table (a);
```

Several rules: `-- pgmlint: disable=MIG001,MIG003`. Use `disable=all` to skip every rule for
that statement. For MIG010, a comment anywhere in the file works.

**Alembic migrations:** add a comment anywhere in the migration file. It applies to the
whole migration.

```python
# pgmlint: disable=MIG001
```

## CI integration

### GitHub Actions

```yaml
- uses: actions/checkout@v4
- uses: adsetsuko0/pg-migration-lint@v0.2.0
  with:
    paths: migrations/
    format: github      # inline annotations on the pull request
```

Inputs: `paths`, `format` (`text | json | sarif | github`), `fail-on`, `output`.
The action lints `.sql` files. For Alembic projects, install the package in your own job and
run `pgmlint alembic`.

Upload findings to GitHub Code Scanning:

```yaml
permissions:
  contents: read
  security-events: write
steps:
  - uses: actions/checkout@v4
  - uses: adsetsuko0/pg-migration-lint@v0.2.0
    with:
      paths: migrations/
      format: sarif
      output: results.sarif
      fail-on: never
  - uses: github/codeql-action/upload-sarif@v3
    with:
      sarif_file: results.sarif
```

### pre-commit

```yaml
repos:
  - repo: https://github.com/adsetsuko0/pg-migration-lint
    rev: v0.1.0
    hooks:
      - id: pgmlint            # lints changed .sql files
```

For Alembic projects there is also `pgmlint-alembic`. It uses `language: system`, so
`pgmlint` and Alembic must be installed in your active environment:

```yaml
      - id: pgmlint-alembic
        args: ["--range", "abc123:head"]   # optional: only new revisions
```

## How it compares

| Tool | Focus |
|---|---|
| [squawk](https://github.com/sbdchd/squawk) | Linter for PostgreSQL migration SQL, framework-independent |
| [strong_migrations](https://github.com/ankane/strong_migrations) | Rails / Ruby |
| [django-migration-linter](https://github.com/3YOURMIND/django-migration-linter) | Django |
| **pgmlint** | Alembic-first workflow, installs with `pip`, every rule explains the lock and the safe rewrite |

If you do not use Alembic, squawk is a mature alternative worth a look. `pgmlint` aims to be
the most convenient option for Python / Alembic teams.

## Known limitations

- PostgreSQL only.
- Rules do not yet take table size or PostgreSQL version into account, so some findings can be
  false positives on small tables. Suppress them with a comment.
- MIG006 flags every `ALTER COLUMN TYPE`, including safe changes such as increasing a
  `varchar` length.
- Alembic mode reports the migration file, not the line inside it.
- Only offline SQL is analyzed. Data migrations written in Python (loops, `op.get_bind()`)
  are not inspected.
- Dynamic mode probes a single table and needs Docker (or your own database via --dsn).

## Roadmap

- Table-size-aware severity
- Baseline file for adopting the linter on existing projects
- More rules (`ALTER TYPE ... ADD VALUE`, `REINDEX`, `VACUUM FULL`, `CLUSTER`)
- Plugin system for custom rules
- Django migrations support

## Development

```bash
git clone https://github.com/adsetsuko0/pg-migration-lint
cd pg-migration-lint
uv sync
uv run pytest
uv run ruff check .
```

Adding a rule: write a check function and a `Rule` entry in `src/pg_migration_lint/rules.py`,
add "bad" and "safe" cases to `tests/test_rules.py`, and write `docs/rules/MIGxxx.md`.

## License

MIT, see [LICENSE](LICENSE).
