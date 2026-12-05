# Changelog

## 0.1.0

- Initial release.
- 10 rules (MIG001–MIG010) for unsafe PostgreSQL operations.
- Alembic offline-mode integration (`pgmlint alembic`).
- Output formats: text, JSON, SARIF, GitHub annotations.
- Inline suppression, `[tool.pgmlint]` config, `--fail-on`.
- pre-commit hook and GitHub Action.