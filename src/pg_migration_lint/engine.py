from pglast import parse_sql

from .models import Finding
from .rules import RULES


def _line_of(sql: str, offset: int) -> int:
    # statement location may include leading whitespace after the previous ';'
    while offset < len(sql) and sql[offset].isspace():
        offset += 1
    return sql.count("\n", 0, offset) + 1


def lint_sql(sql: str, filename: str = "<sql>") -> list[Finding]:
    findings: list[Finding] = []
    for raw in parse_sql(sql):
        line = _line_of(sql, raw.stmt_location)
        for rule in RULES:
            if rule.check(raw.stmt):
                findings.append(Finding(rule, filename, line))
    return findings