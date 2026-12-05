import os

import pytest

pytest.importorskip("psycopg")

from pg_migration_lint.dynamic import measure

DSN = os.environ.get("PGMLINT_TEST_DSN")
pytestmark = pytest.mark.skipif(not DSN, reason="PGMLINT_TEST_DSN is not set")

SETUP = """
DROP TABLE IF EXISTS t;
CREATE TABLE t (id bigserial PRIMARY KEY, a int);
INSERT INTO t (a) SELECT g FROM generate_series(1, 1000000) g;
"""


def test_plain_create_index_blocks_writes_not_reads():
    res = measure(DSN, SETUP, "CREATE INDEX idx_t_a ON t (a);", "t")
    assert res.error is None
    assert res.max_write_wait > 0.2
    assert res.max_read_wait < 0.2
    assert any(mode == "ShareLock" for (_, mode) in res.locks)


def test_concurrent_index_does_not_block_writes():
    res = measure(DSN, SETUP, "CREATE INDEX CONCURRENTLY idx_t_a ON t (a);", "t")
    assert res.error is None
    assert res.max_write_wait < 0.2