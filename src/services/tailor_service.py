"""
Tailoring service: generates customized resume and cover letter for a specific job.

Documents are saved to:
  outputs/{company_slug}_{role_slug}_{YYYYMMDD}/
    ├── resume_{company_slug}.docx
    ├── cover_letter_{company_slug}.docx
    └── job_analysis.json          ← structured JD analysis for reference

All paths are relative to the Job_Seeker project root.
"""
import json
import os
import re
import subprocess
from datetime import date
from pathlib import Path
from typing import Optional
import httpx
from loguru import logger

ANTHROPIC_API_URL = "https://api.anthropic.com/v1/messages"
MODEL = "claude-sonnet-4-20250514"

# Master resume text — loaded once at import time from the project PDF/docx
MASTER_RESUME_PATH = Path("ATS_Resume_MW_2026.pdf")

MASTER_RESUME_TEXT = """
Matthew R. Wyatt | Engineering Director | Manufacturing Engineering & Equipment
mwyatt9214@gmail.com | (703) 474-0933 | Raleigh, NC 27615

EXECUTIVE SUMMARY
Results-oriented leader with extensive expertise in manufacturing, industrial automation, and engineering.
Proven track record driving innovation, scaling manufacturing processes, and delivering operational excellence
across automotive, aerospace, consumer electronics, and biotechnology. Skilled in leading multidisciplinary
teams, large-scale capital projects, and advanced automation/SCADA systems.

EXPERIENCE
Novonesis | Manager, Project Automation | March 2025–Present
- Lead 4 automation engineers aligning resources to business-critical initiatives
- Own resourcing, organization, prioritization of automation projects (3-month to multi-year high-CAPEX)
- Primary interface between automation and process/project engineering stakeholders
- Manage vendor selection and integration of PLC/DCS, SCADA/IIoT, MES (ABB Sattline → ABB 800xA)
- Spearhead AI adoption to augment project execution processes

Biomason, Inc. | Senior Manager, Manufacturing Systems Engineering | Sept 2022–Aug 2024
- Led 10+ engineers across R&D and manufacturing; process development, equipment design, tech transfer
- Owned all factory equipment design, build, qualification, support | Reported to executive suite weekly
- Planned and executed greenfield production facility in Ikast, Denmark (35,000 sqm/year target)
- Implemented SCADA (Ignition), MES (PicoMES), Tableau/Hex dashboards, PostgreSQL infrastructure
- Developed pilot automated fluid systems: product yield +40%, OEE +30%
- R&D testing systems: 24 → 192 samples/week

Astra Space | Manufacturing Engineer, First and Upper Stages | June 2019–July 2020
- Manufacturing lead for propellant tank systems on orbit-reaching rocket
- Validated new propellant scheme; deployed low-cost MES system
- DOE: 40% cryogenic boost on friction stir and TIG welds in 6000 series aluminum

Apple, Inc. | Advanced Manufacturing Engineer, iPhone Technical Operations | Oct 2018–June 2019
- Designed and scaled automated solutions for high-precision, high-volume iPhone production
- Technical lead and PM for system integrators during prototype and mass production ramp

Tesla Motors | Senior Manufacturing Equipment Engineer, Body in White | Feb 2018–Oct 2018
                Manufacturing Equipment Engineer, BIW | May 2016–Feb 2018
                Associate Manufacturing Equipment Engineer, BIW | June 2014–May 2016
- OEE: Model S BIW 50%→95% during ramp from 300→2500 cars/week
- Battery Enclosure line OEE 30%→99%, 1400→4000 parts/week
- Model 3 BIW ramp to 5000 units/week
- Project lead: automated robotic arc welding cell (efficiency +10%, cycle time -20s)

SKILLS
Mechanical & Automation System Design | Robotics, Joining, Tooling, Fluid, Thermal, Mixing
PLC Programming (Rockwell, Automation Direct) | HMI and SCADA (Ignition, FactoryTalk)
MES (PicoMES) | Data Engineering (SQL, PostgreSQL) | Data Visualization (Tableau, Hex)
Python, Machine Learning | CAD (Catia V5/6, Solidworks, NX, Inventor)
Lean Six Sigma | Capital Project Execution | Budget Development
KUKA and FANUC Robotics | Vision Systems (Keyence, Cognex, SensoPart)
Commissioning, FAT/SAT | Vendor Management | Cross-Functional Leadership

EDUCATION
University of Virginia, BS Mechanical Engineering / Minor Materials Science | May 2014
MIT Professional Education, Certificate Applied Data Science & Machine Learning | Feb 2025
"""

ANALYSIS_SYSTEM_PROMPT = """You are an expert technical resume strategist for Matthew Wyatt,
an Engineering Director targeting Director/VP-level manufacturing engineering roles.
Focus areas: robotics, complex automated systems, continuous processes, digital manufacturing,
renewable energy, sustainability. Deprioritize: pharma/life sciences.
Respond ONLY with valid JSON."""

TAILOR_SYSTEM_PROMPT = """You are an expert resume writer. You rewrite resume sections to
match a job description without inventing facts. Use the candidate's real experience
and quantified achievements. Mirror the exact language and keywords from the JD.
Write in first-person implied (no "I"). Be concise and impactful."""

COVER_LETTER_SYSTEM_PROMPT = """You are an expert cover letter writer for senior engineering leaders.
Write in a direct, confident voice. Three tight paragraphs:
1. Why this specific role/company excites them (connect to company mission)
2. Two to three concrete proof points from their experience most relevant to this role
3. Forward-looking close with clear call to action.
No fluff. No generic phrases like "I am writing to apply". Under 300 words."""


async def analyze_job_description(jd_text: str, company: str, role: str) -> dict:
    """
    Parse a job description into structured data:
    top keywords, required skills, nice-to-haves, company mission,
    sector, Workday detection, and tailoring priorities.
    """
    prompt = f"""Analyze this job description for {role} at {company}.

JD:
{jd_text[:4000]}

Return JSON:
{{
  "top_keywords": ["list of 8-12 most important technical/role keywords"],
  "required_skills": ["hard requirements"],
  "nice_to_have": ["preferred but not required"],
  "company_mission": "one sentence",
  "sector": "one of: automotive|aerospace|consumer_electronics|renewable_energy|industrial_automation|semiconductor|food_beverage|mining_materials|startup|other",
  "sustainability_angle": "any sustainability/renewable energy context or null",
  "management_scope": "team size, budget, org structure mentioned",
  "top_3_priorities": ["the 3 things they care most about in this hire"],
  "resume_emphasis": ["which of Matt's experiences to emphasize most"],
  "workday_detected": true/false,
  "fit_notes": "brief honest assessment of fit"
}}"""

    async with httpx.AsyncClient() as client:
        resp = await client.post(
            ANTHROPIC_API_URL,
            headers={"Content-Type": "application/json"},
            json={
                "model": MODEL,
                "max_tokens": 1000,
                "system": ANALYSIS_SYSTEM_PROMPT,
                "messages": [{"role": "user", "content": prompt}],
            },
            timeout=30.0,
        )
        resp.raise_for_status()

    raw = resp.json()["content"][0]["text"].strip()
    raw = re.sub(r"^```json\s*|\s*```$", "", raw, flags=re.MULTILINE)
    return json.loads(raw)


async def tailor_resume_sections(analysis: dict, company: str, role: str) -> dict:
    """
    Return tailored text for key resume sections based on JD analysis.
    """
    keywords = ", ".join(analysis.get("top_keywords", []))
    priorities = "\n".join(f"- {p}" for p in analysis.get("top_3_priorities", []))
    emphasis = "\n".join(f"- {e}" for e in analysis.get("resume_emphasis", []))

    prompt = f"""Tailor Matthew Wyatt's resume for: {role} at {company}

Top JD keywords: {keywords}
Their 3 priorities:
{priorities}
Experience to emphasize:
{emphasis}

Master resume:
{MASTER_RESUME_TEXT}

Return JSON with these keys:
{{
  "tailored_summary": "rewritten executive summary (3-4 sentences max, mirror JD language)",
  "bullet_additions": {{
    "novonesis": ["0-2 new bullets or rewrites that fit the JD"],
    "biomason": ["0-3 new bullets or rewrites"],
    "tesla": ["0-2 new bullets or rewrites"]
  }},
  "skills_to_lead": ["top 6 skills to put first in skills section based on JD"],
  "skills_to_remove": ["any skills less relevant to this specific role"]
}}"""

    async with httpx.AsyncClient() as client:
        resp = await client.post(
            ANTHROPIC_API_URL,
            headers={"Content-Type": "application/json"},
            json={
                "model": MODEL,
                "max_tokens": 1500,
                "system": TAILOR_SYSTEM_PROMPT,
                "messages": [{"role": "user", "content": prompt}],
            },
            timeout=30.0,
        )
        resp.raise_for_status()

    raw = resp.json()["content"][0]["text"].strip()
    raw = re.sub(r"^```json\s*|\s*```$", "", raw, flags=re.MULTILINE)
    return json.loads(raw)


async def write_cover_letter(analysis: dict, company: str, role: str) -> str:
    """Generate a tailored cover letter. Returns plain text."""
    mission = analysis.get("company_mission", "")
    priorities = "\n".join(f"- {p}" for p in analysis.get("top_3_priorities", []))
    sustainability = analysis.get("sustainability_angle") or ""

    prompt = f"""Write a cover letter for Matthew Wyatt applying to {role} at {company}.

Company mission: {mission}
{f"Sustainability angle: {sustainability}" if sustainability else ""}
Their top 3 priorities:
{priorities}

Master resume for proof points:
{MASTER_RESUME_TEXT[:3000]}

Write 3 paragraphs, under 300 words total. No salutation or closing signature needed."""

    async with httpx.AsyncClient() as client:
        resp = await client.post(
            ANTHROPIC_API_URL,
            headers={"Content-Type": "application/json"},
            json={
                "model": MODEL,
                "max_tokens": 800,
                "system": COVER_LETTER_SYSTEM_PROMPT,
                "messages": [{"role": "user", "content": prompt}],
            },
            timeout=30.0,
        )
        resp.raise_for_status()

    return resp.json()["content"][0]["text"].strip()


def build_output_folder(company: str, role: str, applied_date: Optional[date] = None) -> Path:
    """
    Canonical output folder path for a given application.
    Pattern: outputs/{company_slug}_{role_slug}_{YYYYMMDD}/
    All paths stay within the Job_Seeker project directory.
    """
    def slugify(s: str, max_len: int = 30) -> str:
        return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:max_len]

    date_str = (applied_date or date.today()).strftime("%Y%m%d")
    folder = Path("outputs") / f"{slugify(company)}_{slugify(role)}_{date_str}"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def get_resume_path(output_folder: Path, company: str) -> Path:
    slug = re.sub(r"[^a-z0-9]+", "_", company.lower()).strip("_")[:25]
    return output_folder / f"resume_{slug}.docx"


def get_cover_letter_path(output_folder: Path, company: str) -> Path:
    slug = re.sub(r"[^a-z0-9]+", "_", company.lower()).strip("_")[:25]
    return output_folder / f"cover_letter_{slug}.docx"


async def run_tailoring_pipeline(
    company: str,
    role: str,
    jd_text: str,
    applied_date: Optional[date] = None,
) -> dict:
    """
    Full tailoring pipeline:
    1. Analyze JD
    2. Generate tailored resume sections
    3. Generate cover letter
    4. Save analysis JSON
    5. Return paths and analysis for DB logging

    Does NOT write the .docx files (that requires python-docx doc_writer).
    Returns a dict with all content ready for doc_writer.
    """
    logger.info(f"Starting tailoring pipeline for {role} at {company}")

    output_folder = build_output_folder(company, role, applied_date)

    # Step 1: Analyze
    analysis = await analyze_job_description(jd_text, company, role)
    logger.info(f"JD analysis complete — sector: {analysis.get('sector')}, fit: {analysis.get('fit_notes', '')[:80]}")

    # Step 2: Tailor resume
    tailored = await tailor_resume_sections(analysis, company, role)

    # Step 3: Cover letter
    cover_letter_text = await write_cover_letter(analysis, company, role)

    # Step 4: Save analysis for reference
    analysis_path = output_folder / "job_analysis.json"
    with open(analysis_path, "w") as f:
        json.dump({
            "company": company,
            "role": role,
            "generated_date": date.today().isoformat(),
            "analysis": analysis,
            "tailored_sections": tailored,
        }, f, indent=2)

    resume_path = get_resume_path(output_folder, company)
    cover_letter_path = get_cover_letter_path(output_folder, company)

    return {
        "output_folder": str(output_folder),
        "resume_path": str(resume_path),
        "cover_letter_path": str(cover_letter_path),
        "analysis_path": str(analysis_path),
        "analysis": analysis,
        "tailored_sections": tailored,
        "cover_letter_text": cover_letter_text,
        "sector": analysis.get("sector"),
        "workday_detected": analysis.get("workday_detected", False),
    }
