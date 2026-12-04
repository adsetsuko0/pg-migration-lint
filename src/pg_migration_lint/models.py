from collections.abc import Callable
from dataclasses import dataclass

from pglast import ast


@dataclass(frozen=True)
class Rule:
    id: str
    title: str
    why: str   # что заблокируется / почему опасно
    fix: str   # как переписать безопасно
    check: Callable[[ast.Node], bool]


@dataclass(frozen=True)
class Finding:
    rule: Rule
    file: str
    line: int