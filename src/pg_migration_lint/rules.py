from pglast import ast
from pglast.enums import AlterTableType as AT
from pglast.enums import ConstrType

from .models import Rule

# Функции с VOLATILE-волатильностью: default вычисляется для каждой строки
# => на PG11+ это перезапись таблицы. now() сюда НЕ входит (STABLE, безопасно).
VOLATILE_FUNCS = {"random", "clock_timestamp", "timeofday", "gen_random_uuid", "uuid_generate_v4"}


def _cmds(stmt):
    return (stmt.cmds or ()) if isinstance(stmt, ast.AlterTableStmt) else ()


def _is_volatile(expr) -> bool:
    if isinstance(expr, ast.FuncCall):
        return expr.funcname[-1].sval.lower() in VOLATILE_FUNCS
    if isinstance(expr, ast.TypeCast):
        return _is_volatile(expr.arg)
    return False


def _index_not_concurrent(stmt) -> bool:
    return isinstance(stmt, ast.IndexStmt) and not stmt.concurrent


def _add_column_volatile_default(stmt) -> bool:
    for cmd in _cmds(stmt):
        if cmd.subtype == AT.AT_AddColumn and isinstance(cmd.def_, ast.ColumnDef):
            for c in cmd.def_.constraints or ():
                if c.contype == ConstrType.CONSTR_DEFAULT and _is_volatile(c.raw_expr):
                    return True
    return False


def _set_not_null(stmt) -> bool:
    return any(cmd.subtype == AT.AT_SetNotNull for cmd in _cmds(stmt))


RULES: list[Rule] = [
    Rule(
        "MIG001",
        "CREATE INDEX without CONCURRENTLY",
        "Takes a SHARE lock: all writes (INSERT/UPDATE/DELETE) to the table are blocked "
        "for the whole index build. Duration grows with table size.",
        "Use CREATE INDEX CONCURRENTLY. In Alembic run it inside "
        "op.get_context().autocommit_block() since it cannot run in a transaction.",
        _index_not_concurrent,
    ),
    Rule(
        "MIG002",
        "ADD COLUMN with volatile DEFAULT",
        "A volatile default (e.g. random(), gen_random_uuid()) forces a full table rewrite "
        "under ACCESS EXCLUSIVE lock: reads and writes are blocked.",
        "Add the column as nullable without default, backfill in batches, "
        "then SET DEFAULT for new rows.",
        _add_column_volatile_default,
    ),
    Rule(
        "MIG003",
        "ALTER COLUMN SET NOT NULL",
        "Scans the whole table to verify no NULLs while holding ACCESS EXCLUSIVE lock.",
        "Add CHECK (col IS NOT NULL) NOT VALID, then VALIDATE CONSTRAINT, "
        "then SET NOT NULL (on PG12+ the scan is skipped).",
        _set_not_null,
    ),
]