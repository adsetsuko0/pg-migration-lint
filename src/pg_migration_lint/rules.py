from pglast import ast
from pglast.enums import AlterTableType as AT
from pglast.enums import ConstrType, ObjectType, ReindexObjectType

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


def _reindex_not_concurrent(stmt) -> bool:
    if not isinstance(stmt, ast.ReindexStmt) or stmt.kind == ReindexObjectType.REINDEX_OBJECT_SYSTEM:
        return False
    for option in stmt.params or ():
        if option.defname == "concurrently":
            if isinstance(option.arg, ast.Integer):
                return option.arg.ival == 0
            return isinstance(option.arg, ast.String) and option.arg.sval.lower() in {
                "false", "off", "no", "0",
            }
    return True


def _add_column_volatile_default(stmt) -> bool:
    for cmd in _cmds(stmt):
        if cmd.subtype == AT.AT_AddColumn and isinstance(cmd.def_, ast.ColumnDef):
            for c in cmd.def_.constraints or ():
                if c.contype == ConstrType.CONSTR_DEFAULT and _is_volatile(c.raw_expr):
                    return True
    return False


def _set_not_null(stmt) -> bool:
    return any(cmd.subtype == AT.AT_SetNotNull for cmd in _cmds(stmt))



def _add_constraints(stmt):
    for cmd in _cmds(stmt):
        if cmd.subtype == AT.AT_AddConstraint and isinstance(cmd.def_, ast.Constraint):
            yield cmd.def_


def _fk_not_valid_missing(stmt) -> bool:
    return any(c.contype == ConstrType.CONSTR_FOREIGN and not c.skip_validation
               for c in _add_constraints(stmt))


def _check_not_valid_missing(stmt) -> bool:
    return any(c.contype == ConstrType.CONSTR_CHECK and not c.skip_validation
               for c in _add_constraints(stmt))


def _alter_column_type(stmt) -> bool:
    return any(cmd.subtype == AT.AT_AlterColumnType for cmd in _cmds(stmt))


def _add_unique_or_pk(stmt) -> bool:
    # USING INDEX (c.indexname задан) безопасен: индекс уже построен
    return any(c.contype in (ConstrType.CONSTR_UNIQUE, ConstrType.CONSTR_PRIMARY)
               and not c.indexname
               for c in _add_constraints(stmt))


def _drop_column(stmt) -> bool:
    return any(cmd.subtype == AT.AT_DropColumn for cmd in _cmds(stmt))


def _rename(stmt) -> bool:
    return isinstance(stmt, ast.RenameStmt) and stmt.renameType in (
        ObjectType.OBJECT_COLUMN, ObjectType.OBJECT_TABLE)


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


        Rule(
        "MIG004",
        "ADD FOREIGN KEY without NOT VALID",
        "Validates every existing row while holding SHARE ROW EXCLUSIVE lock on both "
        "tables: writes are blocked for the duration of the scan.",
        "ADD CONSTRAINT ... NOT VALID, then ALTER TABLE ... VALIDATE CONSTRAINT in a "
        "separate step (it only takes a SHARE UPDATE EXCLUSIVE lock).",
        _fk_not_valid_missing,
    ),
    Rule(
        "MIG005",
        "ADD CHECK constraint without NOT VALID",
        "Scans the whole table to validate the constraint under ACCESS EXCLUSIVE lock.",
        "ADD CONSTRAINT ... CHECK (...) NOT VALID, then VALIDATE CONSTRAINT separately.",
        _check_not_valid_missing,
    ),
    Rule(
        "MIG006",
        "ALTER COLUMN TYPE",
        "Most type changes rewrite the whole table and rebuild its indexes under "
        "ACCESS EXCLUSIVE lock. Some changes are safe (e.g. increasing varchar length).",
        "Add a new column, backfill in batches, switch the application over, drop the "
        "old column. If the change is known to be binary-compatible, suppress this rule.",
        _alter_column_type,
        severity="warning",
    ),
    Rule(
        "MIG007",
        "ADD UNIQUE / PRIMARY KEY constraint",
        "Builds a unique index while holding ACCESS EXCLUSIVE lock: reads and writes "
        "are blocked until it finishes.",
        "CREATE UNIQUE INDEX CONCURRENTLY first, then "
        "ADD CONSTRAINT ... UNIQUE USING INDEX <index> (instant).",
        _add_unique_or_pk,
    ),
    Rule(
        "MIG008",
        "DROP COLUMN",
        "The lock itself is short, but application instances that still use the column "
        "start failing as soon as the migration runs.",
        "Expand/contract: stop using the column in code, deploy, and drop it in a "
        "later release.",
        _drop_column,
        severity="warning",
    ),
    Rule(
        "MIG009",
        "RENAME COLUMN / TABLE",
        "Instantly breaks every running application instance that uses the old name.",
        "Expand/contract: add the new name, migrate code and data, drop the old one later.",
        _rename,
        severity="warning",
    ),
    Rule(
        "MIG011",
        "REINDEX without CONCURRENTLY",
        "A regular index rebuild blocks writes to the table until it finishes.",
        "On PostgreSQL 12+, use REINDEX INDEX CONCURRENTLY index_name outside a transaction.",
        _reindex_not_concurrent,
    ),
    
]

LOCK_TIMEOUT_RULE = Rule(
    "MIG010",
    "Missing lock_timeout",
    "Without lock_timeout, a migration waiting for a lock queues behind a long-running "
    "query, and every query arriving after it queues behind the migration: the table "
    "appears frozen.",
    "Run SET lock_timeout = '5s' (or SET LOCAL inside the transaction) at the start of "
    "the migration and retry on failure.",
    lambda stmt: False,  # файловое правило: проверяется в engine.py
    severity="warning",
)

ALL_RULES = [*RULES, LOCK_TIMEOUT_RULE]
