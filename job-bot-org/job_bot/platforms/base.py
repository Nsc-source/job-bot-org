"""Abstract base class every platform applier must implement."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class JobListing:
    platform: str
    job_id: str
    title: str
    company: str
    location: str
    url: str
    description: str = ""
    easy_apply: bool = False

    @property
    def uid(self) -> str:
        return f"{self.platform}:{self.job_id}"


class BasePlatform(ABC):
    name: str = "base"

    @abstractmethod
    async def search(self, keywords: str, location: str, max_results: int = 25) -> list[JobListing]:
        """Search for jobs and return listings."""

    @abstractmethod
    async def apply(self, job: JobListing, resume_path: str, cover_letter: str, resume_data) -> bool:
        """Attempt to apply to a job. Return True on success."""
