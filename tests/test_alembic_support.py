from pg_migration_lint.alembic_support import split_by_revision

SAMPLE = """BEGIN;
CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL);
-- Running upgrade  -> aaa111
CREATE INDEX i ON t (a);
INSERT INTO alembic_version (version_num) VALUES ('aaa111');
-- Running upgrade aaa111 -> bbb222
ALTER TABLE t ALTER COLUMN a SET NOT NULL;
UPDATE alembic_version SET version_num='bbb222' WHERE version_num = 'aaa111';
COMMIT;
"""


def test_split_by_revision():
    chunks = split_by_revision(SAMPLE)
    assert [rev for rev, _ in chunks] == ["aaa111", "bbb222"]
    assert "CREATE INDEX" in chunks[0][1]
    assert "SET NOT NULL" in chunks[1][1]