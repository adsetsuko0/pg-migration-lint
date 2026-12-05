from dataclasses import replace
from pathlib import Path

import typer
from rich.console import Console
from rich.markup import escape

from .alembic_support import find_revision_file, generate_sql, split_by_revision, versions_dir
from .config import load_config
from .engine import lint_sql, suppressed_ids
from .models import Finding

app = typer.Typer(help="Linter for unsafe PostgreSQL migrations.")
console = Console()


def _report(findings: list[Finding]) -> None:
    for f in findings:
        where = f"{f.file}:{f.line}" if f.line else f.file
        console.print(f"{escape(where)}  [bold red]{f.rule.id}[/] {f.rule.title}")
        if f.snippet:
            console.print(f"    [dim]SQL:[/] {escape(f.snippet)}")
        console.print(f"    [yellow]Why:[/] {f.rule.why}")
        console.print(f"    [green]Fix:[/] {f.rule.fix}\n")
    if findings:
        console.print(f"[bold red]{len(findings)} problem(s) found[/]")
    else:
        console.print("[bold green]No problems found[/]")
    raise typer.Exit(code=1 if findings else 0)


@app.command()
def lint(paths: list[Path] = typer.Argument(..., exists=True, help="SQL files to check")):  # noqa: B008
    """Lint plain .sql files."""
    cfg = load_config()
    findings: list[Finding] = []
    for path in paths:
        findings += lint_sql(path.read_text(encoding="utf-8"), str(path), cfg.disable)
    _report(findings)


@app.command("alembic")
def alembic_cmd(
    rng: str = typer.Option("base:head", "--range", "-r", help="Alembic revision range"),
    config: Path = typer.Option(Path("alembic.ini"), "--config", "-c"),  # noqa: B008
):
    """Run Alembic in offline mode (--sql) and lint the generated SQL."""
    cfg = load_config()
    try:
        sql = generate_sql(rng, config)
    except RuntimeError as e:
        console.print(f"[red]Alembic error:[/] {escape(str(e))}")
        raise typer.Exit(code=2)

    versions = versions_dir(config)
    findings: list[Finding] = []
    for rev, chunk in split_by_revision(sql):
        path = find_revision_file(rev, versions)
        disabled = set(cfg.disable)
        if Path(path).is_file():  # `# pgmlint: disable=MIG001` в любом месте файла миграции
            disabled |= suppressed_ids(Path(path).read_text(encoding="utf-8"))
        findings += [replace(f, line=0) for f in lint_sql(chunk, path, disabled)]
    _report(findings)