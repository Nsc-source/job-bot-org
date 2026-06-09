"""Core orchestration engine: search → score → apply → track."""
from __future__ import annotations

import asyncio
import time
from pathlib import Path

from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn
from rich.table import Table
from sqlalchemy.orm import Session

from .ai_helper import score_match, generate_cover_letter
from .config import Config
from .database import Job, JobStatus, init_db, upsert_job, mark_applied, mark_failed
from .platforms.base import JobListing
from .platforms.indeed import IndeedPlatform
from .platforms.linkedin import LinkedInPlatform
from .platforms.ziprecruiter import ZipRecruiterPlatform
from .platforms.dice import DicePlatform
from .resume_parser import ResumeData

console = Console()

_PLATFORMS = {
    "indeed": IndeedPlatform,
    "linkedin": LinkedInPlatform,
    "ziprecruiter": ZipRecruiterPlatform,
    "dice": DicePlatform,
}


class JobBotEngine:
    def __init__(self, resume: ResumeData, resume_path: Path):
        self.resume = resume
        self.resume_path = str(resume_path)
        Session = init_db(Config.DB_PATH)
        self._Session = Session

    # ── Public API ────────────────────────────────────────────────────────────

    async def run(
        self,
        keywords: str,
        location: str,
        platforms: list[str] | None = None,
        max_apply: int | None = None,
    ) -> dict:
        chosen = platforms or list(_PLATFORMS.keys())
        cap = max_apply or Config.MAX_APPLICATIONS_PER_RUN
        stats = {"searched": 0, "scored": 0, "applied": 0, "failed": 0, "skipped": 0}

        console.rule("[bold cyan]Job Bot Starting")
        console.print(f"  Keywords : [yellow]{keywords}[/]")
        console.print(f"  Location : [yellow]{location}[/]")
        console.print(f"  Platforms: [yellow]{', '.join(chosen)}[/]")
        console.print(f"  Max apply: [yellow]{cap}[/]")
        console.print()

        all_jobs: list[JobListing] = []

        with Progress(SpinnerColumn(), TextColumn("{task.description}"), console=console) as prog:
            for pname in chosen:
                task = prog.add_task(f"Searching [bold]{pname}[/]…", total=None)
                try:
                    platform = _PLATFORMS[pname]()
                    jobs = await platform.search(keywords, location, max_results=50)
                    all_jobs.extend(jobs)
                    prog.update(task, description=f"[green]✓[/] {pname}: {len(jobs)} jobs found")
                except Exception as exc:
                    prog.update(task, description=f"[red]✗[/] {pname}: {exc}")
                prog.stop_task(task)

        stats["searched"] = len(all_jobs)
        console.print(f"\n[bold]Found {len(all_jobs)} total listings.[/]\n")

        # Score & filter
        scored: list[tuple[int, str, JobListing]] = []
        with Progress(SpinnerColumn(), TextColumn("{task.description}"), BarColumn(),
                      TaskProgressColumn(), console=console) as prog:
            task = prog.add_task("Scoring jobs with AI…", total=len(all_jobs))
            for job in all_jobs:
                try:
                    description = job.description or job.title
                    score, reasoning = score_match(self.resume, job.title, description)
                    scored.append((score, reasoning, job))
                except Exception:
                    scored.append((0, "scoring failed", job))
                prog.advance(task)

        scored.sort(key=lambda x: x[0], reverse=True)
        stats["scored"] = len(scored)

        # Show top results
        self._print_score_table(scored[:15])

        # Apply to qualifying jobs
        applied_count = 0
        with self._Session() as session:
            for score, reasoning, job in scored:
                if applied_count >= cap:
                    break
                db_job = Job(
                    id=job.uid,
                    platform=job.platform,
                    title=job.title,
                    company=job.company,
                    location=job.location,
                    url=job.url,
                    description=job.description,
                    match_score=score,
                    status=JobStatus.FOUND,
                )
                upsert_job(session, db_job)

                if score < Config.MIN_MATCH_SCORE:
                    db_job.status = JobStatus.SKIPPED
                    session.commit()
                    stats["skipped"] += 1
                    continue

                console.print(
                    f"[cyan]→[/] Applying: [bold]{job.title}[/] @ {job.company} "
                    f"([green]{score}%[/] match)"
                )

                cover = generate_cover_letter(self.resume, job.title, job.company, job.description)
                db_job.cover_letter = cover
                db_job.status = JobStatus.APPLYING
                session.commit()

                platform = _PLATFORMS[job.platform]()
                try:
                    success = await platform.apply(
                        job, self.resume_path, cover, self.resume
                    )
                except Exception as exc:
                    success = False
                    reasoning = str(exc)

                if success:
                    mark_applied(session, job.uid)
                    stats["applied"] += 1
                    applied_count += 1
                    console.print(f"  [green]✓ Applied![/]")
                else:
                    mark_failed(session, job.uid, reasoning)
                    stats["failed"] += 1
                    console.print(f"  [red]✗ Failed[/] – {reasoning}")

                await asyncio.sleep(Config.APPLY_DELAY_SECONDS)

        self._print_summary(stats)
        return stats

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _print_score_table(self, scored: list[tuple]) -> None:
        table = Table(title="Top Matches", show_lines=True)
        table.add_column("Score", style="green", width=7)
        table.add_column("Title", style="bold")
        table.add_column("Company")
        table.add_column("Platform", style="dim")
        table.add_column("Reasoning", style="dim", max_width=50)
        for score, reasoning, job in scored:
            color = "green" if score >= 70 else "yellow" if score >= 50 else "red"
            table.add_row(f"[{color}]{score}%[/]", job.title, job.company, job.platform, reasoning)
        console.print(table)
        console.print()

    def _print_summary(self, stats: dict) -> None:
        console.rule("[bold cyan]Run Complete")
        console.print(f"  Listings found  : {stats['searched']}")
        console.print(f"  Jobs scored     : {stats['scored']}")
        console.print(f"  [green]Applied         : {stats['applied']}[/]")
        console.print(f"  [red]Failed          : {stats['failed']}[/]")
        console.print(f"  [dim]Skipped (score) : {stats['skipped']}[/]")
        console.print()
