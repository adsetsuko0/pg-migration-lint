from pathlib import Path

import typer
from rich.console import Console

from .engine import lint_sql

app = typer.Typer(help="Linter for unsafe PostgreSQL migrations.")
console = Console()


@app.command()
def lint(paths: list[Path] = typer.Argument(..., exists=True, help="SQL files to check")):  # noqa: B008    
    total = 0
    for path in paths:
        for f in lint_sql(path.read_text(encoding="utf-8"), str(path)):
            total += 1
            console.print(f"{f.file}:{f.line}  [bold red]{f.rule.id}[/] {f.rule.title}")
            console.print(f"    [yellow]Why:[/] {f.rule.why}")
            console.print(f"    [green]Fix:[/] {f.rule.fix}\n")
    if total:
        console.print(f"[bold red]{total} problem(s) found[/]")
    else:
        console.print("[bold green]No problems found[/]")
    raise typer.Exit(code=1 if total else 0)