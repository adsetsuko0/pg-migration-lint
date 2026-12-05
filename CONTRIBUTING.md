# Contributing

## Setup

```bash
git clone https://github.com/adsetsuko0/pg-migration-lint
cd pg-migration-lint
uv sync
uv run pytest
uv run ruff check .
```

## Adding a rule

1. In `src/pg_migration_lint/rules.py`, write a check function that takes a parsed statement
   and returns `True` when it is unsafe.
2. Add a `Rule` entry to `RULES` with an id (`MIGxxx`), title, why, fix and severity.
3. Add "bad" and "safe" SQL cases to `tests/test_rules.py`. Safe cases protect against false positives.
4. Write `docs/rules/MIGxxx.md` and add the rule to the table in `README.md`.

## Pull requests

- Keep changes focused, one rule or fix per PR.
- Tests and `ruff check` must pass.