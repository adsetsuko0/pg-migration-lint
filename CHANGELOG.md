# Changelog

## 0.2.0

- Dynamic mode: `pgmlint measure` runs a migration in a disposable PostgreSQL container
  (or on your own database via `--dsn`) and measures lock waits for reads and writes,
  sampling `pg_locks`.
- New optional extra: `pip install "pg-migration-lint[dynamic]"`.
- Alembic bookkeeping statements are stripped before execution.

## 0.1.0

- Initial release.
- 10 rules (MIG001–MIG010) for unsafe PostgreSQL operations.
- Alembic offline-mode integration (`pgmlint alembic`).
- Output formats: text, JSON, SARIF, GitHub annotations.
- Inline suppression, `[tool.pgmlint]` config, `--fail-on`.
- pre-commit hook and GitHub Action.

