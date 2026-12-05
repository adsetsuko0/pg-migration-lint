from pg_migration_lint.alembic_support import strip_alembic_bookkeeping
from pg_migration_lint.engine import split_statements


def test_split_statements():
    parts = split_statements("-- c\nSELECT 1;\n\nCREATE INDEX i ON t (a);")
    assert len(parts) == 2
    assert parts[1].startswith("CREATE INDEX")


def test_strip_alembic_bookkeeping():
    sql = (
        "CREATE TABLE alembic_version (\n  version_num VARCHAR(32) NOT NULL, \n"
        "  CONSTRAINT p PRIMARY KEY (version_num)\n);\n\n"
        "CREATE INDEX i ON t (a);\n\n"
        "INSERT INTO alembic_version (version_num) VALUES ('a');\n\n"
        "UPDATE alembic_version SET version_num='b' WHERE alembic_version.version_num = 'a';"
    )
    out = strip_alembic_bookkeeping(sql)
    assert "alembic_version" not in out
    assert "CREATE INDEX" in out