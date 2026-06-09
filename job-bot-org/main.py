#!/usr/bin/env python3
"""Job Bot CLI – automated job application engine."""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from job_bot.config import Config
from job_bot.database import init_db, Job, JobStatus
from job_bot.engine import JobBotEngine
from job_bot.resume_parser import parse_resume

app = typer.Typer(
    name="job-bot",
    help="Automated job application engine – applies to jobs on your behalf.",
    add_completion=False,
)
console = Console()


def _banner() -> None:
    console.print(Panel.fit(
        "[bold cyan]Job Bot[/]  –  Automated Job Application Engine\n"
        "[dim]Powered by Playwright + Claude AI[/]",
        border_style="cyan",
    ))


@app.command()
def run(
    keywords: str = typer.Argument(..., help="Job title / keywords to search"),
    location: str = typer.Argument(..., help="City, state or 'remote'"),
    resume: Path = typer.Option(Config.RESUME_PATH, "--resume", "-r"),
    platforms: Optional[str] = typer.Option(None, "--platforms", "-p"),
    max_apply: int = typer.Option(Config.MAX_APPLICATIONS_PER_RUN, "--max", "-m"),
    min_score: int = typer.Option(Config.MIN_MATCH_SCORE, "--min-score", "-s"),
    headless: bool = typer.Option(Config.HEADLESS, "--headless/--no-headless"),
    dry_run: bool = typer.Option(False, "--dry-run"),
) -> None:
    """Search and automatically apply for jobs matching your resume."""
    _banner()
    Config.RESUME_PATH = resume
    Config.MIN_MATCH_SCORE = min_score
    Config.MAX_APPLICATIONS_PER_RUN = max_apply
    Config.HEADLESS = headless

    errors = Config.validate()
    if errors:
        for e in errors:
            console.print(f"[red]✗[/] {e}")
        raise typer.Exit(1)

    console.print(f"[dim]Parsing resume:[/] {resume}")
    try:
        resume_data = parse_resume(resume)
        console.print(f"[green]✓[/] {resume_data.summary()}\n")
    except Exception as exc:
        console.print(f"[red]Failed to parse resume:[/] {exc}")
        raise typer.Exit(1)

    platform_list = [p.strip() for p in platforms.split(",")] if platforms else None

    if dry_run:
        console.print("[yellow]Dry-run mode:[/] will score jobs but not submit applications.")
        max_apply = 0

    engine = JobBotEngine(resume_data, resume)
    asyncio.run(engine.run(keywords, location, platform_list, max_apply))


@app.command()
def status(
    limit: int = typer.Option(30, "--limit", "-n"),
    filter_status: Optional[str] = typer.Option(None, "--status"),
) -> None:
    """Show the status of recent job applications."""
    _banner()
    SessionFactory = init_db(Config.DB_PATH)
    with SessionFactory() as session:
        q = session.query(Job).order_by(Job.found_at.desc())
        if filter_status:
            q = q.filter(Job.status == filter_status)
        jobs = q.limit(limit).all()

    if not jobs:
        console.print("[dim]No applications recorded yet.[/]")
        return

    table = Table(title=f"Application Tracker (last {limit})", show_lines=True)
    table.add_column("Status", width=12)
    table.add_column("Score", width=7)
    table.add_column("Title")
    table.add_column("Company")
    table.add_column("Platform", style="dim")
    table.add_column("Date", style="dim", width=12)

    status_colours = {
        "applied": "green", "failed": "red", "skipped": "dim",
        "applying": "yellow", "found": "cyan", "interview": "bold green",
        "rejected": "red", "offer": "bold magenta",
    }
    for j in jobs:
        colour = status_colours.get(j.status, "white")
        score_str = f"{j.match_score:.0f}%" if j.match_score else "-"
        date_str = j.applied_at.strftime("%Y-%m-%d") if j.applied_at else (
            j.found_at.strftime("%Y-%m-%d") if j.found_at else "-"
        )
        table.add_row(f"[{colour}]{j.status}[/]", score_str, j.title or "-",
                      j.company or "-", j.platform or "-", date_str)
    console.print(table)


@app.command()
def stats() -> None:
    """Show aggregate application statistics."""
    _banner()
    SessionFactory = init_db(Config.DB_PATH)
    with SessionFactory() as session:
        all_jobs = session.query(Job).all()

    if not all_jobs:
        console.print("[dim]No data yet. Run the bot first.[/]")
        return

    from collections import Counter
    by_status = Counter(j.status for j in all_jobs)
    by_platform = Counter(j.platform for j in all_jobs)

    table = Table(title="Statistics")
    table.add_column("Metric")
    table.add_column("Value", style="bold")
    table.add_row("Total listings", str(len(all_jobs)))
    for s, count in sorted(by_status.items(), key=lambda x: -x[1]):
        table.add_row(f"  {s}", str(count))
    table.add_section()
    for p, count in sorted(by_platform.items(), key=lambda x: -x[1]):
        table.add_row(f"  {p}", str(count))
    applied = [j for j in all_jobs if j.status == "applied" and j.match_score]
    if applied:
        avg = sum(j.match_score for j in applied) / len(applied)
        table.add_row("Avg match score (applied)", f"{avg:.1f}%")
    console.print(table)


if __name__ == "__main__":
    app()
