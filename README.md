# MigrationLint

A static linter for PostgreSQL migrations that detects potentially unsafe schema changes before they reach production.

## Example output

```text
migrations/001.sql:4  MIG001 CREATE INDEX without CONCURRENTLY
    Why: Writes to the table are blocked during the index build.
    Fix: Use CREATE INDEX CONCURRENTLY.

1 problem(s) found
```

## Rules

| ID | Rule | Description |
|---|---|---|
| MIG001 | CREATE INDEX without CONCURRENTLY | Detects index creation that may block writes. |
| MIG002 | ADD COLUMN with volatile DEFAULT | Detects column additions that may cause a full table rewrite. |
| MIG003 | ALTER COLUMN SET NOT NULL | Detects operations that may require a full table scan. |

## Status: early development

MigrationLint is under active development. Currently supports basic SQL analysis using `pglast` and three PostgreSQL migration safety rules.