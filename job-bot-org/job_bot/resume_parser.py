"""Parse PDF and DOCX resumes into plain text + structured data."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import pdfplumber
from docx import Document


@dataclass
class ResumeData:
    raw_text: str = ""
    name: str = ""
    email: str = ""
    phone: str = ""
    location: str = ""
    skills: list[str] = field(default_factory=list)
    experience_years: int = 0
    education: list[str] = field(default_factory=list)
    job_titles: list[str] = field(default_factory=list)

    def summary(self) -> str:
        parts = []
        if self.name:
            parts.append(f"Name: {self.name}")
        if self.email:
            parts.append(f"Email: {self.email}")
        if self.skills:
            parts.append(f"Skills: {', '.join(self.skills[:15])}")
        if self.job_titles:
            parts.append(f"Past titles: {', '.join(self.job_titles[:5])}")
        if self.experience_years:
            parts.append(f"Experience: ~{self.experience_years} years")
        return " | ".join(parts)


def _extract_pdf(path: Path) -> str:
    text_parts: list[str] = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            t = page.extract_text()
            if t:
                text_parts.append(t)
    return "\n".join(text_parts)


def _extract_docx(path: Path) -> str:
    doc = Document(str(path))
    return "\n".join(p.text for p in doc.paragraphs if p.text.strip())


def _parse_email(text: str) -> str:
    m = re.search(r"[\w.+-]+@[\w-]+\.[a-zA-Z]{2,}", text)
    return m.group(0) if m else ""


def _parse_phone(text: str) -> str:
    m = re.search(r"(\+?\d[\d\s\-().]{7,}\d)", text)
    return m.group(0).strip() if m else ""


def _parse_name(text: str) -> str:
    # Heuristic: first non-empty line that has 2-4 capitalised words
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        words = line.split()
        if 2 <= len(words) <= 4 and all(w[0].isupper() for w in words if w.isalpha()):
            return line
    return ""


_COMMON_SKILLS = [
    "python", "java", "javascript", "typescript", "c++", "c#", "go", "rust",
    "sql", "postgresql", "mysql", "mongodb", "redis", "elasticsearch",
    "react", "angular", "vue", "node.js", "django", "flask", "fastapi",
    "aws", "gcp", "azure", "docker", "kubernetes", "terraform", "ansible",
    "git", "linux", "machine learning", "deep learning", "pytorch", "tensorflow",
    "data analysis", "pandas", "numpy", "spark", "kafka", "rabbitmq",
    "rest api", "graphql", "microservices", "ci/cd", "agile", "scrum",
    "html", "css", "tailwind", "figma", "product management",
]

_TITLE_PATTERNS = [
    r"(?:senior|junior|lead|principal|staff)?\s*(?:software|data|ml|ai|backend|frontend|full.?stack|devops|cloud|platform)\s*(?:engineer|developer|architect|scientist|analyst)",
    r"(?:product|engineering|technical|project)\s*manager",
    r"(?:data|business)\s*analyst",
    r"(?:ux|ui)\s*designer",
    r"(?:director|vp|head)\s+of\s+\w+",
]


def _parse_skills(text: str) -> list[str]:
    lower = text.lower()
    return [s for s in _COMMON_SKILLS if s in lower]


def _parse_titles(text: str) -> list[str]:
    lower = text.lower()
    found: list[str] = []
    for pat in _TITLE_PATTERNS:
        for m in re.finditer(pat, lower):
            title = m.group(0).strip()
            if title not in found:
                found.append(title)
    return found


def _estimate_years(text: str) -> int:
    # Count distinct year references in experience section
    years = set(re.findall(r"\b(19[89]\d|20[012]\d)\b", text))
    if len(years) >= 2:
        span = max(int(y) for y in years) - min(int(y) for y in years)
        return min(span, 30)
    return 0


def parse_resume(path: Path) -> ResumeData:
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        raw = _extract_pdf(path)
    elif suffix in (".docx", ".doc"):
        raw = _extract_docx(path)
    elif suffix == ".txt":
        raw = path.read_text(encoding="utf-8", errors="ignore")
    else:
        raise ValueError(f"Unsupported resume format: {suffix}")

    return ResumeData(
        raw_text=raw,
        name=_parse_name(raw),
        email=_parse_email(raw),
        phone=_parse_phone(raw),
        skills=_parse_skills(raw),
        experience_years=_estimate_years(raw),
        job_titles=_parse_titles(raw),
    )
