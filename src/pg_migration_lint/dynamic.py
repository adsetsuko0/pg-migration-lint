import threading
import time
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import dataclass, field

import psycopg
from psycopg import sql

from .engine import split_statements

# Какие режимы блокировки таблицы мешают DML (ROW EXCLUSIVE) и SELECT (ACCESS SHARE)
BLOCKS_WRITES = {"ShareLock", "ShareRowExclusiveLock", "ExclusiveLock", "AccessExclusiveLock"}
BLOCKS_READS = {"AccessExclusiveLock"}
BLOCK_THRESHOLD = 0.1  # секунд: ожидание дольше этого считаем блокировкой

LOCKS_QUERY = """
SELECT c.relname, l.mode
FROM pg_locks l
JOIN pg_class c ON c.oid = l.relation
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE l.pid = %s AND l.locktype = 'relation' AND l.granted
  AND c.relkind IN ('r', 'p')
  AND n.nspname NOT IN ('pg_catalog', 'information_schema')
"""


@dataclass
class Result:
    timings: list[tuple[str, float]] = field(default_factory=list)
    total: float = 0.0
    max_write_wait: float = 0.0
    max_read_wait: float = 0.0
    locks: dict[tuple[str, str], float] = field(default_factory=dict)
    error: str | None = None
    warnings: list[str] = field(default_factory=list)


class _Worker(threading.Thread):
    def __init__(self, dsn: str):
        super().__init__(daemon=True)
        self.dsn = dsn
        self.halt = threading.Event()
        self.error: str | None = None

    def run(self) -> None:
        try:
            with psycopg.connect(self.dsn, autocommit=True) as conn:
                self.loop(conn)
        except Exception as e:  # noqa: BLE001  (error is reported to the user)
            self.error = str(e).strip()

    def loop(self, conn: psycopg.Connection) -> None:
        raise NotImplementedError


class _Prober(_Worker):
    """Многократно берёт блокировку на таблицу и замеряет, сколько ждал."""

    def __init__(self, dsn: str, table: str, mode: str):
        super().__init__(dsn)
        ident = sql.Identifier(*table.split("."))
        self.query = sql.SQL("LOCK TABLE {} IN {} MODE").format(ident, sql.SQL(mode))
        self.max_wait = 0.0

    def loop(self, conn: psycopg.Connection) -> None:
        while not self.halt.is_set():
            t0 = time.perf_counter()
            with conn.transaction():
                conn.execute(self.query)
            self.max_wait = max(self.max_wait, time.perf_counter() - t0)
            time.sleep(0.01)


class _LockSampler(_Worker):
    """Каждые 20 мс смотрит, какие блокировки держит сессия миграции."""

    def __init__(self, dsn: str, pid: int):
        super().__init__(dsn)
        self.pid = pid
        self.held: dict[tuple[str, str], float] = defaultdict(float)

    def loop(self, conn: psycopg.Connection) -> None:
        last = time.perf_counter()
        while not self.halt.is_set():
            rows = conn.execute(LOCKS_QUERY, (self.pid,)).fetchall()
            now = time.perf_counter()
            for relname, mode in rows:
                self.held[(relname, mode)] += now - last
            last = now
            time.sleep(0.02)


def measure(dsn: str, setup_sql: str | None, migration_sql: str, table: str) -> Result:
    if setup_sql:
        with psycopg.connect(dsn, autocommit=True) as conn:
            conn.execute(setup_sql)

    statements = split_statements(migration_sql)
    result = Result()

    with psycopg.connect(dsn, autocommit=True) as mig:
        writer = _Prober(dsn, table, "ROW EXCLUSIVE")
        reader = _Prober(dsn, table, "ACCESS SHARE")
        sampler = _LockSampler(dsn, mig.info.backend_pid)
        workers = (writer, reader, sampler)
        for w in workers:
            w.start()
        time.sleep(0.5)  # базовая линия: пробы работают без миграции

        start = time.perf_counter()
        try:
            for stmt in statements:
                t0 = time.perf_counter()
                mig.execute(stmt)
                result.timings.append((" ".join(stmt.split()), time.perf_counter() - t0))
        except psycopg.Error as e:
            result.error = str(e).strip()
            try:
                mig.execute("ROLLBACK")  # иначе блокировки останутся и пробы зависнут
            except psycopg.Error:
                pass
        result.total = time.perf_counter() - start

        time.sleep(0.3)
        for w in workers:
            w.halt.set()
        for w in workers:
            w.join(timeout=30)

    result.max_write_wait = writer.max_wait
    result.max_read_wait = reader.max_wait
    result.locks = {k: v for k, v in sampler.held.items() if k[1] in BLOCKS_WRITES}
    for name, w in (("write probe", writer), ("read probe", reader), ("lock sampler", sampler)):
        if w.error:
            result.warnings.append(f"{name} failed: {w.error}. Results may be incomplete.")
    return result


@contextmanager
def temporary_postgres(image: str = "postgres:16"):
    from testcontainers.postgres import PostgresContainer

    container = None
    try:
        container = PostgresContainer(image)
        container.start()
    except Exception as e:
        raise RuntimeError(
            f"Could not start a PostgreSQL container. Is Docker running? ({e})"
        ) from e
    try:
        host = container.get_container_host_ip()
        port = container.get_exposed_port(5432)
        yield (
            f"postgresql://{container.username}:{container.password}"
            f"@{host}:{port}/{container.dbname}"
        )
    finally:
        container.stop()