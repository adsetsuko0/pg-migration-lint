import re

from pglast import parse_sql

from .models import Finding
from .rules import RULES

# Комментарий SQL (--) или Python (#). Без \s в классе, чтобы не захватить следующую строку.
DISABLE_RE = re.compile(r"(?:--|#)\s*pgmlint:\s*disable=([A-Za-z0-9_, \t]+)")


def suppressed_ids(text: str) -> set[str]:
    ids: set[str] = set()
    for m in DISABLE_RE.finditer(text):
        ids |= {s.strip().upper() for s in m.group(1).split(",") if s.strip()}
    return ids


def _first_code_line(text: str) -> tuple[int, str]:
    """Индекс первой строки с кодом (не пустой, не комментарий) и её текст."""
    for i, line in enumerate(text.splitlines()):
        s = line.strip()
        if s and not s.startswith("--"):
            return i, s[:100]
    return 0, ""

def _byte_start(sql: str, data: bytes, loc: int) -> int:
    """Смещение начала запроса в байтах (pglast может отдавать и байты, и символы)."""
    if loc <= 0:
        return 0
    if data[loc - 1:loc] == b";":  # смещение уже в байтах: перед ним стоит ';'
        return loc
    return len(sql[:loc].encode("utf-8"))  # иначе это символы: переводим в байты


def lint_sql(sql: str, filename: str = "<sql>",
             disabled: frozenset[str] | set[str] = frozenset()) -> list[Finding]:
    data = sql.encode("utf-8")
    stmts = parse_sql(sql)
    # у первого запроса берём текст с начала файла, чтобы захватить комментарии над ним
    starts = [0] + [_byte_start(sql, data, s.stmt_location) for s in stmts[1:]]
    ends = starts[1:] + [len(data)]
    findings: list[Finding] = []
    for raw, start, end in zip(stmts, starts, ends):
        text = data[start:end].decode("utf-8", errors="replace")
        offset, snippet = _first_code_line(text)
        line = data[:start].count(b"\n") + 1 + offset
        off = disabled | suppressed_ids(text)
        if "ALL" in off:
            continue
        for rule in RULES:
            if rule.id not in off and rule.check(raw.stmt):
                findings.append(Finding(rule, filename, line, snippet))
    return findings