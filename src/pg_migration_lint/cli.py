from dataclasses import replace
from enum import Enum
from pathlib import Path

import typer
from rich.console import Console
from rich.markup import escape

from . import reporters
from .alembic_support import (
    find_revision_file,
    generate_sql,
    split_by_revision,
    strip_alembic_bookkeeping,
    versions_dir,
)
from .config import load_config
from .engine import lint_sql, suppressed_ids
from .models import Finding
from .rules import ALL_RULES

app = typer.Typer(help="Linter for unsafe PostgreSQL migrations.")
console = Console()


def _version_cb(value: bool):
    if value:
        typer.echo(reporters._version())
        raise typer.Exit()


@app.callback()
def main(
    version: bool = typer.Option(
        False, "--version", callback=_version_cb, is_eager=True, help="Show version and exit"
    ),
):
    """Linter for unsafe PostgreSQL migrations."""


@app.command()
def explain(rule_id: str = typer.Argument(..., help="Rule id, e.g. MIG001")):
    """Show the details of a rule."""
    rule = next((r for r in ALL_RULES if r.id == rule_id.upper()), None)
    if rule is None:
        console.print(f"[red]Unknown rule:[/] {escape(rule_id)}")
        raise typer.Exit(code=2)
    console.print(f"[bold]{rule.id}[/] {rule.title} ({rule.severity})")
    console.print(f"[yellow]Why:[/] {rule.why}")
    console.print(f"[green]Fix:[/] {rule.fix}")
    

SKIP_DIRS = {".venv", "venv", "node_modules", ".git", "__pycache__"}


class Format(str, Enum):
    text = "text"
    json = "json"
    sarif = "sarif"
    github = "github"


class FailOn(str, Enum):
    error = "error"
    warning = "warning"
    never = "never"


def _expand(paths: list[Path]) -> list[Path]:
    files: list[Path] = []
    for p in paths:
        if p.is_dir():
            files += sorted(
                f for f in p.rglob("*.sql") if not SKIP_DIRS & set(f.relative_to(p).parts)
            )
        else:
            files.append(p)
    return files


def _print_text(findings: list[Finding]) -> None:
    for f in findings:
        where = f"{f.file}:{f.line}" if f.line else f.file
        color = "red" if f.rule.severity == "error" else "yellow"
        console.print(
            f"{escape(where)}  [bold {color}]{f.rule.id}[/] {f.rule.title} "
            f"[dim]({f.rule.severity})[/]"
        )
        if f.snippet:
            console.print(f"    [dim]SQL:[/] {escape(f.snippet)}")
        console.print(f"    [yellow]Why:[/] {f.rule.why}")
        console.print(f"    [green]Fix:[/] {f.rule.fix}\n")
    errors = sum(1 for f in findings if f.rule.severity == "error")
    if findings:
        console.print(
            f"[bold red]{errors} error(s)[/], "
            f"[bold yellow]{len(findings) - errors} warning(s)[/]"
        )
    else:
        console.print("[bold green]No problems found[/]")


def _finish(findings: list[Finding], fmt: Format, output: Path | None, fail_on: FailOn):
    if fmt is Format.text:
        _print_text(findings)
    else:
        render = {
            Format.json: reporters.to_json,
            Format.sarif: reporters.to_sarif,
            Format.github: reporters.to_github,
        }[fmt]
        rendered = render(findings)
        if output:
            output.write_text(rendered, encoding="utf-8")
        else:
            typer.echo(rendered)
    errors = sum(1 for f in findings if f.rule.severity == "error")
    failed = (fail_on is FailOn.error and errors > 0) or (
        fail_on is FailOn.warning and len(findings) > 0
    )
    raise typer.Exit(code=1 if failed else 0)


@app.command()
def lint(
    paths: list[Path] = typer.Argument(..., exists=True, help="SQL files or directories"),
    fmt: Format = typer.Option(Format.text, "--format", "-f", help="Output format"),
    output: Path | None = typer.Option(None, "--output", "-o", help="Write report to file"),
    fail_on: FailOn = typer.Option(FailOn.error, "--fail-on", help="Exit 1 on: error|warning|never"),
):
    """Lint plain .sql files."""
    cfg = load_config()
    findings: list[Finding] = []
    for path in _expand(paths):
        findings += lint_sql(path.read_text(encoding="utf-8"), str(path), cfg.disable)
    _finish(findings, fmt, output, fail_on)


@app.command("alembic")
def alembic_cmd(
    rng: str = typer.Option("base:head", "--range", "-r", help="Alembic revision range"),
    config: Path = typer.Option(Path("alembic.ini"), "--config", "-c"),
    fmt: Format = typer.Option(Format.text, "--format", "-f", help="Output format"),
    output: Path | None = typer.Option(None, "--output", "-o", help="Write report to file"),
    fail_on: FailOn = typer.Option(FailOn.error, "--fail-on", help="Exit 1 on: error|warning|never"),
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
        if Path(path).is_file():
            disabled |= suppressed_ids(Path(path).read_text(encoding="utf-8"))
        findings += [replace(f, line=0) for f in lint_sql(chunk, path, disabled)]
    _finish(findings, fmt, output, fail_on)



def _print_measure(res, table: str, threshold: float, blocks_reads) -> None:
    console.print("\n[bold]Statements[/]")
    for stmt, secs in res.timings:
        console.print(f"  {secs:7.2f}s  {escape(stmt[:90])}")

    console.print("\n[bold]Heavy locks held by the migration[/]")
    if not res.locks:
        console.print("  none observed")
    for (rel, mode), secs in sorted(res.locks.items(), key=lambda kv: -kv[1]):
        blocks = "reads and writes" if mode in blocks_reads else "writes"
        console.print(f"  {escape(rel)}: {mode}, ~{secs:.2f}s (blocks {blocks})")

    console.print(f"\n[bold]Impact on {escape(table)}[/]")
    for label, wait in (("Writes", res.max_write_wait), ("Reads", res.max_read_wait)):
        color = "red" if wait >= threshold else "green"
        console.print(f"  {label}: longest wait [{color}]{wait * 1000:.0f} ms[/]")

    for w in res.warnings:
        console.print(f"[yellow]Warning:[/] {escape(w)}")
    if res.error:
        console.print(f"[red]Migration failed:[/] {escape(res.error)}")


@app.command("measure")
def measure_cmd(
    migration: Path | None = typer.Argument(None, exists=True, help="SQL file to run"),
    table: str = typer.Option(..., "--table", "-t", help="Table to probe for lock waits"),
    setup: Path | None = typer.Option(None, "--setup", exists=True, help="SQL that creates and seeds the schema"),
    dsn: str | None = typer.Option(None, "--dsn", help="Use an existing database instead of Docker"),
    image: str = typer.Option("postgres:16", "--image", help="Docker image"),
    rng: str | None = typer.Option(None, "--range", "-r", help="Alembic range instead of a SQL file"),
    config: Path = typer.Option(Path("alembic.ini"), "--config", "-c"),
    max_wait: float = typer.Option(1.0, "--max-wait", help="Exit 1 if writes or reads wait longer (seconds)"),
    yes: bool = typer.Option(False, "--yes", help="Do not ask for confirmation with --dsn"),
):
    """Run a migration on a real PostgreSQL and measure lock waits (needs the [dynamic] extra)."""
    try:
        from .dynamic import BLOCK_THRESHOLD, BLOCKS_READS, measure, temporary_postgres
    except ImportError:
        console.print("[red]Dynamic mode needs extras:[/] pip install 'pg-migration-lint[dynamic]'")
        raise typer.Exit(code=2)

    if migration is None and rng is None:
        console.print("[red]Give a SQL file or --range for Alembic[/]")
        raise typer.Exit(code=2)

    try:
        if migration is not None:
            migration_sql = migration.read_text(encoding="utf-8")
        else:
            migration_sql = strip_alembic_bookkeeping(generate_sql(rng, config))
        setup_sql = setup.read_text(encoding="utf-8") if setup else None

        if dsn:
            if not yes:
                typer.confirm("Setup and migration will run on this database. Continue?", abort=True)
            res = measure(dsn, setup_sql, migration_sql, table)
        else:
            console.print("Starting a temporary PostgreSQL in Docker (first run pulls the image)...")
            with temporary_postgres(image) as url:
                res = measure(url, setup_sql, migration_sql, table)
    except RuntimeError as e:
        console.print(f"[red]Error:[/] {escape(str(e))}")
        raise typer.Exit(code=2)

    _print_measure(res, table, BLOCK_THRESHOLD, BLOCKS_READS)
    too_slow = max(res.max_write_wait, res.max_read_wait) > max_wait
    raise typer.Exit(code=1 if (res.error or too_slow) else 0)