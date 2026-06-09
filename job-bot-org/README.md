# Job Bot

Fully automated job application engine. Upload your resume once – the bot searches Indeed, LinkedIn, ZipRecruiter, and Dice, scores each listing with Claude AI (or keyword matching as a free fallback), generates a tailored cover letter, and submits applications without human interaction.

## Features

- Resume parsing: PDF, DOCX, TXT
- Multi-platform: Indeed, LinkedIn, ZipRecruiter, Dice
- AI match scoring (Claude) with keyword fallback (no API key needed)
- Auto-generated cover letters per job
- Human-like browser automation (Playwright + anti-detection)
- Google OAuth SSO support
- SQLite application tracker
- Rich CLI with progress bars and tables

## Quick Start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium
cp .env.example .env  # edit with your credentials
```

```bash
# Apply to data engineer jobs in Hyderabad
python main.py run "data engineer" "Hyderabad, India"

# Dry-run (score only, don't apply)
python main.py run "data analyst" "India" --dry-run

# Specific platforms
python main.py run "data engineer" "Hyderabad" --platforms linkedin,indeed --max 10

# Check status
python main.py status
python main.py stats
```

## Configuration

See `.env.example` for all options. `ANTHROPIC_API_KEY` is optional – the bot uses keyword scoring when it's not set.

India jobs: Indeed automatically routes to `in.indeed.com` when location contains "india".
