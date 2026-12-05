import pytest

from pg_migration_lint.engine import lint_sql


def ids(sql: str) -> list[str]:
    return [f.rule.id for f in lint_sql(sql)]


@pytest.mark.parametrize("sql, rule_id", [
    ("CREATE INDEX i ON t (a);", "MIG001"),
    ("CREATE UNIQUE INDEX i ON t (a);", "MIG001"),
    ("ALTER TABLE t ADD COLUMN c uuid DEFAULT gen_random_uuid();", "MIG002"),
    ("ALTER TABLE t ALTER COLUMN c SET NOT NULL;", "MIG003"),
    # --- новые ---
    ("ALTER TABLE t ADD CONSTRAINT fk FOREIGN KEY (a) REFERENCES o (id);", "MIG004"),
    ("ALTER TABLE t ADD CONSTRAINT c CHECK (a > 0);", "MIG005"),
    ("ALTER TABLE t ALTER COLUMN a TYPE bigint;", "MIG006"),
    ("ALTER TABLE t ADD CONSTRAINT u UNIQUE (a);", "MIG007"),
    ("ALTER TABLE t ADD PRIMARY KEY (id);", "MIG007"),
    ("ALTER TABLE t DROP COLUMN a;", "MIG008"),
    ("ALTER TABLE t RENAME COLUMN a TO b;", "MIG009"),
    ("ALTER TABLE t RENAME TO t2;", "MIG009"),
])
def test_bad_sql_is_flagged(sql, rule_id):
    assert ids(sql) == [rule_id]


@pytest.mark.parametrize("sql", [
    "CREATE INDEX CONCURRENTLY i ON t (a);",
    "ALTER TABLE t ADD COLUMN c int DEFAULT 0;",
    "ALTER TABLE t ADD COLUMN c timestamptz DEFAULT now();",
    "ALTER TABLE t ALTER COLUMN c DROP NOT NULL;",
    "SELECT 1;",
    # --- новые ---
    "ALTER TABLE t ADD CONSTRAINT fk FOREIGN KEY (a) REFERENCES o (id) NOT VALID;",
    "ALTER TABLE t VALIDATE CONSTRAINT fk;",
    "ALTER TABLE t ADD CONSTRAINT c CHECK (a > 0) NOT VALID;",
    "ALTER TABLE t ADD CONSTRAINT u UNIQUE USING INDEX idx;",
])
def test_safe_sql_is_not_flagged(sql):
    assert ids(sql) == []

def test_line_numbers():
    sql = "SELECT 1;\n\nCREATE INDEX i ON t (a);"
    assert lint_sql(sql)[0].line == 3



def test_inline_suppression():
    sql = "-- pgmlint: disable=MIG001\nCREATE INDEX i ON t (a);\nCREATE INDEX j ON t (b);"
    assert [(f.rule.id, f.line) for f in lint_sql(sql)] == [("MIG001", 3)]


def test_disabled_via_argument():
    assert lint_sql("CREATE INDEX i ON t (a);", disabled={"MIG001"}) == []


def test_non_ascii_comments_dont_shift_lines():
    sql = "-- комментарий\nSELECT 1;\nCREATE INDEX i ON t (a);"
    assert lint_sql(sql)[0].line == 3