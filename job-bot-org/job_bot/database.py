"""SQLite-backed tracker for jobs found, applied, and rejected."""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from pathlib import Path

from sqlalchemy import create_engine, Column, String, Integer, DateTime, Text, Float
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    pass


class JobStatus(str, Enum):
    FOUND = "found"
    SKIPPED = "skipped"          # below match threshold
    APPLYING = "applying"
    APPLIED = "applied"
    FAILED = "failed"
    INTERVIEW = "interview"
    REJECTED = "rejected"
    OFFER = "offer"


class Job(Base):
    __tablename__ = "jobs"

    id = Column(String, primary_key=True)   # platform:job_id
    platform = Column(String, nullable=False)
    title = Column(String)
    company = Column(String)
    location = Column(String)
    url = Column(String)
    description = Column(Text)
    match_score = Column(Float, default=0.0)
    cover_letter = Column(Text)
    status = Column(String, default=JobStatus.FOUND)
    notes = Column(Text)
    found_at = Column(DateTime, default=datetime.utcnow)
    applied_at = Column(DateTime)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


def init_db(db_path: Path) -> sessionmaker:
    engine = create_engine(f"sqlite:///{db_path}", echo=False)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)


def upsert_job(session: Session, job: Job) -> Job:
    existing = session.get(Job, job.id)
    if existing:
        return existing
    session.add(job)
    session.commit()
    return job


def mark_applied(session: Session, job_id: str, notes: str = "") -> None:
    job = session.get(Job, job_id)
    if job:
        job.status = JobStatus.APPLIED
        job.applied_at = datetime.utcnow()
        job.notes = notes
        session.commit()


def mark_failed(session: Session, job_id: str, reason: str = "") -> None:
    job = session.get(Job, job_id)
    if job:
        job.status = JobStatus.FAILED
        job.notes = reason
        session.commit()
