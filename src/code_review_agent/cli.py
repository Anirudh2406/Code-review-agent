"""CLI entry point for the code review agent."""

from __future__ import annotations

import sys
from enum import Enum
from pathlib import Path

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from .agent.graph import review_file, review_file_no_llm
from .models.findings import Severity

app = typer.Typer(
    name="code-review",
    help="AI-powered Python code review agent",
    add_completion=False,
)
console = Console()


class OutputFormat(str, Enum):
    markdown = "markdown"
    json = "json"
    table = "table"


@app.command("file")
def review_single_file(
    path: Path = typer.Argument(..., help="Path to the Python file to review"),
    output: OutputFormat = typer.Option(OutputFormat.table, "--output", "-o", help="Output format"),
    no_llm: bool = typer.Option(False, "--no-llm", help="Skip LLM review (static analysis only)"),
    auto_refine: bool = typer.Option(False, "--auto-refine", help="Enable autonomous refinement loop"),
    refine_threshold: int = typer.Option(8500, "--refine-threshold", help="Target score for refinement (1-10,000)"),
    refine_max_iter: int = typer.Option(3, "--refine-max-iter", help="Max refinement iterations"),
) -> None:
    """Review a single Python file."""
    if not path.exists():
        console.print(f"[red]Error:[/red] File not found: {path}")
        raise typer.Exit(1)
    if not path.suffix == ".py":
        console.print(f"[red]Error:[/red] Not a Python file: {path}")
        raise typer.Exit(1)

    if auto_refine:
        from .refinement.auto_refine import refine_until_threshold

        console.print(f"[bold blue]Reviewing with refinement:[/bold blue] {path}")
        console.print(
            f"  Target: {refine_threshold}/10,000 | "
            f"Max iterations: {refine_max_iter}"
        )
        with console.status("[bold green]Running refinement loop..."):
            result = refine_until_threshold(
                str(path),
                threshold=refine_threshold,
                max_iter=refine_max_iter,
                use_llm=not no_llm,
            )
        _display_refinement_result(result, output)
        return

    console.print(f"[bold blue]Reviewing:[/bold blue] {path}")
    with console.status("[bold green]Running analysis..."):
        if no_llm:
            report = review_file_no_llm(str(path))
        else:
            report = review_file(str(path))

    _display_report(report, output)


@app.command("dir")
def review_directory(
    path: Path = typer.Argument(".", help="Directory containing Python files"),
    output: OutputFormat = typer.Option(OutputFormat.table, "--output", "-o", help="Output format"),
    no_llm: bool = typer.Option(False, "--no-llm", help="Skip LLM review (static analysis only)"),
    recursive: bool = typer.Option(True, "--recursive/--no-recursive", help="Recurse into subdirectories"),
) -> None:
    """Review all Python files in a directory."""
    if not path.is_dir():
        console.print(f"[red]Error:[/red] Not a directory: {path}")
        raise typer.Exit(1)

    pattern = "**/*.py" if recursive else "*.py"
    py_files = sorted(path.glob(pattern))
    py_files = [f for f in py_files if not any(p.startswith(".") for p in f.parts)]

    if not py_files:
        console.print("[yellow]No Python files found.[/yellow]")
        raise typer.Exit(0)

    console.print(f"[bold blue]Reviewing {len(py_files)} files in:[/bold blue] {path}")
    total_findings = 0

    for file in py_files:
        console.print(f"\n[bold]--- {file} ---[/bold]")
        with console.status(f"[green]Analyzing {file.name}..."):
            if no_llm:
                report = review_file_no_llm(str(file))
            else:
                report = review_file(str(file))
        _display_report(report, output)
        total_findings += len(report.findings)

    console.print(f"\n[bold]Total findings across {len(py_files)} files: {total_findings}[/bold]")


def _display_report(report, output: OutputFormat) -> None:
    if output == OutputFormat.markdown:
        console.print(report.to_markdown())
    elif output == OutputFormat.json:
        console.print(report.to_json())
    else:
        _display_table(report)


def _display_table(report) -> None:
    if not report.findings:
        console.print(Panel("[green]No issues found. Code looks clean!", title="Result"))
        return

    table = Table(title=f"Review: {report.file_path}", show_lines=True)
    table.add_column("Sev", style="bold", width=10)
    table.add_column("Line", width=6, justify="right")
    table.add_column("Category", width=16)
    table.add_column("Title")
    table.add_column("Source", width=14)

    severity_styles = {
        Severity.CRITICAL: "bold red",
        Severity.HIGH: "red",
        Severity.MEDIUM: "yellow",
        Severity.LOW: "cyan",
        Severity.INFO: "dim",
    }

    for f in report.findings:
        style = severity_styles.get(f.severity, "")
        table.add_row(
            f"[{style}]{f.severity.value.upper()}[/{style}]",
            str(f.location.start_line),
            f.category.value,
            f.title,
            f.source.value,
        )

    console.print(table)

    summary = report.summary
    console.print(
        f"\n[bold]Summary:[/bold] {summary.total_findings} findings | "
        f"Risk score: {summary.risk_score:.1f} | "
        f"Duration: {report.review_duration_ms:.0f}ms"
    )


def _display_refinement_result(result: dict, output: OutputFormat) -> None:
    """Display the autonomous refinement loop results."""
    iterations = result["iterations"]

    console.print("\n[bold]Refinement Iterations[/bold]")
    iter_table = Table(show_lines=True)
    iter_table.add_column("#", width=3, justify="right")
    iter_table.add_column("Score", width=10, justify="right")
    iter_table.add_column("Delta", width=8, justify="right")
    iter_table.add_column("Weak Dimensions", width=30)
    iter_table.add_column("Added", width=7, justify="right")
    iter_table.add_column("Time", width=10, justify="right")

    for it in iterations:
        delta_str = f"{it['delta']:+.0f}" if it["delta"] else "—"
        iter_table.add_row(
            str(it["iteration"]),
            f"{it['overall_score']:.0f}",
            delta_str,
            ", ".join(it["weak_dimensions"]) or "none",
            str(it["findings_added"]),
            f"{it['duration_ms']:.0f}ms",
        )

    console.print(iter_table)

    if result["converged"]:
        status = "[green]CONVERGED[/green]"
    else:
        status = "[yellow]MAX ITERATIONS REACHED[/yellow]"

    console.print(f"\n[bold]Status:[/bold] {status}")
    console.print(f"[bold]Final Score:[/bold] {result['final_score']:.0f}/10,000")
    console.print(f"[bold]Total Time:[/bold] {result['total_duration_ms']:.0f}ms")

    if iterations:
        last = iterations[-1]
        if last.get("score_breakdown"):
            console.print("\n[bold]Dimension Breakdown[/bold]")
            dim_table = Table(show_lines=True)
            dim_table.add_column("Dimension", width=20)
            dim_table.add_column("Score", width=10, justify="right")
            dim_table.add_column("Status", width=12)
            for dim, score in sorted(last["score_breakdown"].items()):
                badge = "[green]OK[/green]" if score >= 85 else "[red]WEAK[/red]"
                dim_table.add_row(dim, f"{score:.0f}/100", badge)
            console.print(dim_table)

    console.print("\n[bold]Review Report[/bold]")
    _display_report(result["report"], output)


if __name__ == "__main__":
    app()
