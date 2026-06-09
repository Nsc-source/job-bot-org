from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()


class Config:
    # AI (optional — falls back to keyword scoring if not set)
    ANTHROPIC_API_KEY: str = os.getenv("ANTHROPIC_API_KEY", "")

    # Google account used for all platform logins via "Sign in with Google"
    GOOGLE_EMAIL: str = os.getenv("GOOGLE_EMAIL", "")
    GOOGLE_PASSWORD: str = os.getenv("GOOGLE_PASSWORD", "")

    # Per-platform overrides (falls back to Google credentials if blank)
    INDEED_EMAIL: str = os.getenv("INDEED_EMAIL", "")
    INDEED_PASSWORD: str = os.getenv("INDEED_PASSWORD", "")

    LINKEDIN_EMAIL: str = os.getenv("LINKEDIN_EMAIL", "")
    LINKEDIN_PASSWORD: str = os.getenv("LINKEDIN_PASSWORD", "")

    ZIPRECRUITER_EMAIL: str = os.getenv("ZIPRECRUITER_EMAIL", "")
    ZIPRECRUITER_PASSWORD: str = os.getenv("ZIPRECRUITER_PASSWORD", "")

    DICE_EMAIL: str = os.getenv("DICE_EMAIL", "")
    DICE_PASSWORD: str = os.getenv("DICE_PASSWORD", "")

    MAX_APPLICATIONS_PER_RUN: int = int(os.getenv("MAX_APPLICATIONS_PER_RUN", "20"))
    MIN_MATCH_SCORE: int = int(os.getenv("MIN_MATCH_SCORE", "60"))
    APPLY_DELAY_SECONDS: int = int(os.getenv("APPLY_DELAY_SECONDS", "5"))
    HEADLESS: bool = os.getenv("HEADLESS", "true").lower() == "true"

    DB_PATH: Path = Path(os.getenv("DB_PATH", "job_bot.db"))
    RESUME_PATH: Path = Path(os.getenv("RESUME_PATH", "resume.pdf"))

    @classmethod
    def email_for(cls, platform: str) -> str:
        mapping = {
            "indeed": cls.INDEED_EMAIL or cls.GOOGLE_EMAIL,
            "linkedin": cls.LINKEDIN_EMAIL or cls.GOOGLE_EMAIL,
            "ziprecruiter": cls.ZIPRECRUITER_EMAIL or cls.GOOGLE_EMAIL,
            "dice": cls.DICE_EMAIL or cls.GOOGLE_EMAIL,
        }
        return mapping.get(platform, cls.GOOGLE_EMAIL)

    @classmethod
    def password_for(cls, platform: str) -> str:
        mapping = {
            "indeed": cls.INDEED_PASSWORD or cls.GOOGLE_PASSWORD,
            "linkedin": cls.LINKEDIN_PASSWORD or cls.GOOGLE_PASSWORD,
            "ziprecruiter": cls.ZIPRECRUITER_PASSWORD or cls.GOOGLE_PASSWORD,
            "dice": cls.DICE_PASSWORD or cls.GOOGLE_PASSWORD,
        }
        return mapping.get(platform, cls.GOOGLE_PASSWORD)

    @classmethod
    def validate(cls) -> list[str]:
        errors: list[str] = []
        if not cls.RESUME_PATH.exists():
            errors.append(f"Resume not found at: {cls.RESUME_PATH}")
        if not cls.GOOGLE_EMAIL and not cls.LINKEDIN_EMAIL:
            errors.append("No login credentials set — add GOOGLE_EMAIL/GOOGLE_PASSWORD to .env")
        return errors
