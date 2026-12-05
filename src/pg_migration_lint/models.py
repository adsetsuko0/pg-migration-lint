from collections.abc import Callable
from dataclasses import dataclass

from pglast import ast


@dataclass(frozen=True)
class Rule:
    id: str
    title: str
    why: str
    fix: str
    check: Callable[[ast.Node], bool]
    severity: str = "error"  # "error" | "warning"


@dataclass(frozen=True)
class Finding:
    rule: Rule
    file: str
    line: int
    snippet: str = ""