import tomllib
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Config:
    disable: set[str] = field(default_factory=set)


def load_config(start: Path | None = None) -> Config:
    """Ищет pyproject.toml вверх по дереву от start (по умолчанию cwd)."""
    start = (start or Path.cwd()).resolve()
    for directory in (start, *start.parents):
        path = directory / "pyproject.toml"
        if path.is_file():
            data = tomllib.loads(path.read_text(encoding="utf-8"))
            section = data.get("tool", {}).get("pgmlint", {})
            return Config(disable={s.upper() for s in section.get("disable", [])})
    return Config()