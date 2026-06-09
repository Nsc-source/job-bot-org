"""Resume matching, cover letter generation, and form-filling.
Uses Claude AI when ANTHROPIC_API_KEY is set, otherwise falls back to
keyword-based scoring and template responses.
"""
from __future__ import annotations

import json
import re

from .config import Config
from .resume_parser import ResumeData


def _ai_available() -> bool:
    return bool(Config.ANTHROPIC_API_KEY)


def _get_client():
    import anthropic
    return anthropic.Anthropic(api_key=Config.ANTHROPIC_API_KEY)


# ── Keyword-based fallback scoring ────────────────────────────────────────────

def _keyword_score(resume: ResumeData, job_title: str, job_description: str) -> tuple[int, str]:
    text = (job_title + " " + job_description).lower()

    matched = [s for s in resume.skills if s in text]
    title_match = any(t in text for t in resume.job_titles)

    if resume.skills:
        skill_score = int((len(matched) / max(len(resume.skills), 1)) * 70)
    else:
        skill_score = 30

    title_bonus = 20 if title_match else 0
    score = min(skill_score + title_bonus + 10, 99)

    reasoning = f"Matched skills: {', '.join(matched[:5]) or 'none'}"
    if title_match:
        reasoning += " | Title match"
    return score, reasoning


def score_match(resume: ResumeData, job_title: str, job_description: str) -> tuple[int, str]:
    """Return (score 0-100, reasoning)."""
    if not _ai_available():
        return _keyword_score(resume, job_title, job_description)

    prompt = f"""You are a recruitment expert. Score how well this resume matches the job.

RESUME SUMMARY:
{resume.raw_text[:3000]}

JOB TITLE: {job_title}
JOB DESCRIPTION:
{job_description[:2000]}

Respond with ONLY valid JSON like:
{{"score": 75, "reasoning": "Strong Python skills match, missing Go experience"}}"""

    resp = _get_client().messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=300,
        messages=[{"role": "user", "content": prompt}],
    )
    text = resp.content[0].text.strip()
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if m:
        data = json.loads(m.group(0))
        return int(data.get("score", 0)), data.get("reasoning", "")
    return 0, "Could not parse AI response"


def generate_cover_letter(resume: ResumeData, job_title: str, company: str, job_description: str) -> str:
    """Generate a cover letter (template fallback if no API key)."""
    if not _ai_available():
        skills_str = ", ".join(resume.skills[:6]) if resume.skills else "data engineering and analytics"
        return (
            f"Dear Hiring Manager,\n\n"
            f"I am writing to express my interest in the {job_title} position at {company}. "
            f"With my background in {skills_str}, I am confident I can contribute meaningfully to your team.\n\n"
            f"In my previous roles I have built strong expertise in data governance, ETL pipeline design "
            f"using Oracle Data Integrator, and delivering trusted insights through SQL, Python, and Power BI. "
            f"At Amazon I reduced data quality false positives by 15% through optimised metadata workflows.\n\n"
            f"I would welcome the opportunity to discuss how my experience aligns with your needs. "
            f"Thank you for your consideration.\n\nSincerely,\n{resume.name or 'Nikhil Sai Charan Medidi'}"
        )

    prompt = f"""Write a concise, professional cover letter (3 short paragraphs, max 200 words)
for {resume.name or 'the applicant'} applying to the {job_title} role at {company}.

RESUME HIGHLIGHTS:
{resume.raw_text[:2000]}

JOB DESCRIPTION (key points):
{job_description[:1500]}

Write only the letter body, no subject line, no placeholders."""

    resp = _get_client().messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=500,
        messages=[{"role": "user", "content": prompt}],
    )
    return resp.content[0].text.strip()


def answer_application_question(question: str, resume: ResumeData) -> str:
    """Answer a free-text application question (simple fallback if no API key)."""
    q = question.lower()
    if not _ai_available():
        if any(w in q for w in ("year", "experience", "how long", "how many")):
            return "3 years"
        if any(w in q for w in ("salary", "ctc", "expect", "package")):
            return "Open to discussion based on role and responsibilities"
        if any(w in q for w in ("notice", "join", "available", "start")):
            return "I can join within 30 days"
        if any(w in q for w in ("location", "relocat", "city")):
            return "Hyderabad, India"
        if any(w in q for w in ("skill", "tool", "technolog")):
            return "Oracle Data Integrator, Collibra, SQL, Python, Power BI, GCP"
        return "I have relevant experience and am eager to contribute to this role."

    prompt = f"""Answer this job application question briefly and professionally (1-3 sentences max).
RESUME:
{resume.raw_text[:2000]}
QUESTION: {question}
Answer only, no preamble."""
    resp = _get_client().messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=200,
        messages=[{"role": "user", "content": prompt}],
    )
    return resp.content[0].text.strip()
