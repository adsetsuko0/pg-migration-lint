import configparser
import re
import subprocess
import sys
from pathlib import Path

RUNNING = re.compile(r"^-- Running upgrade (.*?) -> (\S+)", re.MULTILINE)
_BOOKKEEPING = re.compile(
    r"^(?:CREATE TABLE alembic_version\s*\(.*?\)\s*;"
    r"|(?:UPDATE|INSERT INTO|DELETE FROM)\s+alembic_version\b[^;]*;)",
    re.MULTILINE | re.DOTALL | re.IGNORECASE,
)


def strip_alembic_bookkeeping(sql: str) -> str:
    return _BOOKKEEPING.sub("", sql)


def generate_sql(rng: str, config: Path) -> str:
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", str(config), "upgrade", rng, "--sql"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "alembic failed")
    return result.stdout


def split_by_revision(sql: str) -> list[tuple[str, str]]:
    """[(revision_id, sql_chunk)]: кусок = текст после маркера до следующего маркера."""
    matches = list(RUNNING.finditer(sql))
    chunks = []
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(sql)
        chunks.append((m.group(2).rstrip(","), sql[m.end():end]))
    return chunks


def versions_dir(config: Path) -> Path:
    cp = configparser.ConfigParser(interpolation=None)
    cp.read(config, encoding="utf-8")
    location = cp.get("alembic", "script_location", fallback="alembic")
    location = location.replace("%(here)s", str(config.resolve().parent))
    return Path(location) / "versions"


def find_revision_file(rev: str, versions: Path) -> str:
    pattern = re.compile(
        rf"""^revision\s*(?::\s*str\s*)?=\s*['"]{re.escape(rev)}['"]""", re.MULTILINE)
    for path in versions.glob("*.py"):
        if pattern.search(path.read_text(encoding="utf-8")):
            return str(path)
    return rev  # не нашли файл: покажем хотя бы id ревизии