import pytest

from pg_migration_lint.engine import lint_sql


def ids(sql: str) -> list[str]:
    return [f.rule.id for f in lint_sql(sql)]


@pytest.mark.parametrize("sql, rule_id", [
    ("CREATE INDEX i ON t (a);", "MIG001"),
    ("CREATE UNIQUE INDEX i ON t (a);", "MIG001"),
    ("ALTER TABLE t ADD COLUMN c uuid DEFAULT gen_random_uuid();", "MIG002"),
    ("ALTER TABLE t ALTER COLUMN c SET NOT NULL;", "MIG003"),
])
def test_bad_sql_is_flagged(sql, rule_id):
    assert ids(sql) == [rule_id]


@pytest.mark.parametrize("sql", [
    "CREATE INDEX CONCURRENTLY i ON t (a);",
    "ALTER TABLE t ADD COLUMN c int DEFAULT 0;",            # константа: безопасно на PG11+
    "ALTER TABLE t ADD COLUMN c timestamptz DEFAULT now();", # STABLE: безопасно
    "ALTER TABLE t ALTER COLUMN c DROP NOT NULL;",
    "SELECT 1;",
])
def test_safe_sql_is_not_flagged(sql):
    assert ids(sql) == []


def test_line_numbers():
    sql = "SELECT 1;\n\nCREATE INDEX i ON t (a);"
    assert lint_sql(sql)[0].line == 3