"""
Job discovery service.

Sources:
  - Indeed MCP (primary structured source)
  - LinkedIn via web search
  - ZipRecruiter via web search / web fetch
  - Gmail MCP (job alert emails, recruiter outreach)

Filters out pharma/life sciences unless explicitly overridden.
Prioritizes manufacturing equipment, robotics, automation, digitization,
renewable energy, and sustainability roles.
"""
import os
import re
import httpx
from typing import Optional
from loguru import logger

ANTHROPIC_API_URL = "https://api.anthropic.com/v1/messages"
MODEL = "claude-sonnet-4-20250514"

# ─── Target role keywords ────────────────────────────────────────────────────
TARGET_TITLES = [
    "Director of Engineering",
    "Director of Manufacturing Engineering",
    "Director of Automation",
    "VP of Engineering",
    "VP Manufacturing",
    "Head of Engineering",
    "Senior Director Engineering",
    "Engineering Director",
    "Director of Manufacturing Technology",
    "Director of Digital Manufacturing",
    "Director of Industrial Automation",
    "Director of Robotics",
]

TARGET_SECTORS = [
    "automotive", "aerospace", "consumer electronics", "semiconductor",
    "renewable energy", "solar", "wind", "energy storage", "battery",
    "electric vehicle", "EV", "industrial automation", "robotics",
    "food and beverage", "mining", "metals", "materials", "advanced manufacturing",
    "digital manufacturing", "Industry 4.0", "IIoT",
]

# Sectors to deprioritize (not hard-exclude — user can override)
DEPRIORITIZE_SECTORS = [
    "pharmaceutical", "pharma", "biotech", "life sciences",
    "clinical", "FDA", "GMP", "cGMP", "medical device",
]

# ─── System prompt for job evaluation ────────────────────────────────────────
EVAL_SYSTEM_PROMPT = """You are a job search assistant for Matthew Wyatt, an Engineering Director
with 10+ years in manufacturing, automation, robotics, and SCADA/MES systems.
He is targeting senior director/VP-level engineering roles.

PRIORITIZE roles in:
- Manufacturing equipment engineering, robotics, complex automated systems
- Continuous process industries (automotive, aerospace, consumer electronics, semiconductor)
- Renewable energy, sustainability, EV/battery manufacturing
- Digital manufacturing, Industry 4.0, IIoT, MES/SCADA
- Startup and growth-stage companies in manufacturing or energy

DEPRIORITIZE (do not hard exclude, flag clearly):
- Pharmaceutical, biotech, life sciences, medical devices

Respond ONLY with valid JSON. No preamble or explanation."""

EVAL_PROMPT_TEMPLATE = """Evaluate this job posting for Matthew Wyatt:

Title: {title}
Company: {company}
Location: {location}
Description excerpt:
{description}

Return JSON:
{{
  "fit_score": 1-10,
  "sector": "one of: automotive|aerospace|consumer_electronics|renewable_energy|industrial_automation|semiconductor|food_beverage|mining_materials|startup|other",
  "is_deprioritized": true/false,
  "deprioritize_reason": "string or null",
  "key_matches": ["list of matching skills/experience"],
  "concerns": ["list of concerns or gaps"],
  "workday_detected": true/false,
  "recommendation": "apply|consider|skip",
  "one_line_summary": "one sentence why this is or isn't a good fit"
}}"""


async def evaluate_job_posting(
    title: str,
    company: str,
    location: str,
    description: str,
) -> dict:
    """
    Use Claude to score a job posting for fit.
    Returns structured evaluation dict.
    """
    prompt = EVAL_PROMPT_TEMPLATE.format(
        title=title, company=company, location=location,
        description=description[:3000]  # trim very long JDs
    )

    async with httpx.AsyncClient() as client:
        resp = await client.post(
            ANTHROPIC_API_URL,
            headers={"Content-Type": "application/json"},
            json={
                "model": MODEL,
                "max_tokens": 600,
                "system": EVAL_SYSTEM_PROMPT,
                "messages": [{"role": "user", "content": prompt}],
            },
            timeout=30.0,
        )
        resp.raise_for_status()
        data = resp.json()

    raw = data["content"][0]["text"].strip()
    # Strip markdown fences if present
    raw = re.sub(r"^```json\s*|\s*```$", "", raw, flags=re.MULTILINE)

    import json
    return json.loads(raw)


def is_workday_url(url: str) -> bool:
    """Detect if a job URL is on Workday."""
    return bool(re.search(r"myworkdayjobs\.com|wd\d+\.myworkdayjobs", url or "", re.IGNORECASE))


def extract_workday_ids(url: str) -> tuple[Optional[str], Optional[str]]:
    """
    Extract Workday company slug and job ID from a Workday URL.
    Example: https://acme.wd5.myworkdayjobs.com/en-US/acme_careers/job/Raleigh/Director-Eng_R12345
    Returns: ("acme", "R12345")
    """
    company_match = re.match(r"https?://([^.]+)\.wd\d+\.myworkdayjobs\.com", url)
    job_id_match = re.search(r"_([A-Z0-9\-]+)$", url.rstrip("/"))
    company = company_match.group(1) if company_match else None
    job_id = job_id_match.group(1) if job_id_match else None
    return company, job_id


# ─── Search query builders ────────────────────────────────────────────────────

def build_indeed_queries() -> list[dict]:
    """Build Indeed MCP search_jobs parameter sets."""
    base_titles = [
        "Director of Engineering Manufacturing",
        "Director Automation Robotics",
        "VP Manufacturing Engineering",
        "Director Digital Manufacturing",
        "Director of Manufacturing Technology",
        "Engineering Director Renewable Energy",
    ]
    queries = []
    for title in base_titles:
        queries.append({
            "query": title,
            "location": "Raleigh, NC",
            "radius": 50,
            "remote": True,
        })
        queries.append({
            "query": title,
            "location": "United States",
            "remote": True,
        })
    return queries


def build_linkedin_search_queries() -> list[str]:
    """Web search queries for LinkedIn job postings."""
    return [
        'site:linkedin.com/jobs "director of engineering" "manufacturing" "automation" -pharma -biotech',
        'site:linkedin.com/jobs "director" "robotics" "manufacturing" "automation" 2026',
        'site:linkedin.com/jobs "VP engineering" "manufacturing" "renewable energy" OR "EV" OR "battery"',
        'site:linkedin.com/jobs "engineering director" "digital manufacturing" OR "Industry 4.0" OR "IIoT"',
        'site:linkedin.com/jobs "director" "manufacturing equipment" "automation" "SCADA" OR "MES"',
    ]


def build_ziprecruiter_search_queries() -> list[str]:
    """Web search queries for ZipRecruiter postings."""
    return [
        'site:ziprecruiter.com "director of engineering" "manufacturing" "automation" -pharma',
        'site:ziprecruiter.com "VP engineering" "manufacturing" "robotics" OR "automation"',
        'site:ziprecruiter.com "engineering director" "renewable energy" OR "solar" OR "EV"',
        'site:ziprecruiter.com "director" "manufacturing technology" "digitization" OR "digital"',
    ]


def build_gmail_search_queries() -> list[str]:
    """Gmail MCP search queries to surface job alerts and recruiter outreach."""
    return [
        "subject:(job alert) (director OR VP) (engineering OR automation OR manufacturing)",
        "subject:(new jobs) (director OR VP) engineering manufacturing",
        "from:(recruiter) (director) (engineering OR automation OR manufacturing)",
        "subject:(opportunity) (director) (engineering) newer_than:14d",
        "from:(linkedin.com) subject:(job alert) director engineering",
        "from:(indeed.com) subject:(job alert) director",
        "from:(ziprecruiter.com) director engineering",
    ]


logger.info("Discovery service loaded.")
