"""
Workday application automation helper.

Workday is used by many large manufacturers (Siemens, GE, Honeywell, Tesla, etc.)
as their applicant tracking system. The ATS URL pattern is:

  https://{company}.wd{N}.myworkdayjobs.com/en-US/{career_site}/job/{location}/{title}_{req_id}

This module provides:
  1. Detection of Workday job URLs
  2. Pre-fill data package generation (structured data matching Workday form fields)
  3. Application checklist to speed up manual submission
  4. Known Workday company slugs for major manufacturers Matthew would target

IMPORTANT: Workday requires human interaction for final submission.
This module speeds up the process by preparing all data in advance —
it does NOT auto-submit. You always click the final button.

Claude in Chrome can assist with navigating Workday and filling standard
text fields once you initiate the process and confirm each step.
"""

import re
from dataclasses import dataclass, field
from typing import Optional

# ─── Known Workday employer slugs (manufacturing/energy targets) ─────────────
# Pattern: subdomain at {slug}.wd{N}.myworkdayjobs.com
KNOWN_WORKDAY_EMPLOYERS = {
    # Automotive / EV
    "tesla": "tesla",
    "ford": "ford",
    "gm": "gm",
    "rivian": "rivian",
    "lucidmotors": "lucidmotors",
    "canoo": "canoo",

    # Aerospace
    "boeing": "boeing",
    "ge": "geaerospace",
    "lockheedmartin": "lmcareers",
    "rtx": "rtx",

    # Industrial / Automation
    "siemens": "siemens",
    "honeywell": "honeywell",
    "abbusa": "abb",
    "rockwellautomation": "rockwellautomation",
    "emerson": "emerson",
    "schneider": "schneiderelectric",
    "danfoss": "danfoss",

    # Renewable energy / sustainability
    "vestas": "vestas",
    "ge_vernova": "gevernova",
    "firstsolar": "firstsolar",
    "sunrun": "sunrun",
    "enphase": "enphase",
    "sunnova": "sunnova",

    # Consumer electronics / semiconductor
    "apple": "apple",
    "samsung": "samsung",
    "intel": "intel",
    "qualcomm": "qualcomm",
    "applied_materials": "appliedmaterials",

    # Industrial / diversified
    "3m": "3m",
    "parker": "parkerhannifin",
    "illinois_tool": "itw",
    "eaton": "eaton",
    "dover": "dover",
    "roper": "roper",
}


@dataclass
class WorkdayPrefillPackage:
    """
    Structured data ready to paste/fill into a Workday application form.
    All fields match standard Workday question patterns.
    """
    # Personal
    first_name: str = "Matthew"
    last_name: str = "Wyatt"
    email: str = "mwyatt9214@gmail.com"
    phone: str = "703-474-0933"
    city: str = "Raleigh"
    state: str = "NC"
    zip_code: str = "27615"
    country: str = "United States"
    linkedin_url: str = "https://www.linkedin.com/in/matthewwyatt15"

    # Work authorization
    authorized_to_work_us: bool = True
    requires_sponsorship: bool = False
    visa_type: str = ""

    # Employment preferences (filled per application)
    desired_salary: str = ""         # Fill based on comp range found in JD
    relocation_willing: bool = True
    remote_preference: str = "Open to hybrid or remote"

    # Cover letter / resume
    resume_path: str = ""
    cover_letter_path: str = ""

    # Standard Workday dropdowns
    highest_degree: str = "Bachelor's Degree"
    degree_field: str = "Mechanical Engineering"
    school: str = "University of Virginia"
    grad_year: str = "2014"

    # Application-specific (set per job)
    company: str = ""
    role: str = ""
    job_req_id: str = ""
    referral_source: str = ""        # How did you hear about us?

    # Standard essay questions (pre-written, edit per role)
    why_company: str = ""            # Filled by tailoring service
    value_add: str = ""              # Filled by tailoring service


def detect_workday(url: str) -> bool:
    """Return True if the URL is a Workday job posting."""
    return bool(re.search(
        r"myworkdayjobs\.com|wd\d+\.myworkdayjobs",
        url or "",
        re.IGNORECASE
    ))


def parse_workday_url(url: str) -> dict:
    """
    Parse a Workday URL into its components.

    Input:  https://tesla.wd1.myworkdayjobs.com/en-US/Tesla/job/Fremont-CA/Director-Manufacturing_R12345-1
    Output: {
      "company_slug": "tesla",
      "wd_version": "wd1",
      "career_site": "Tesla",
      "job_title_slug": "Director-Manufacturing",
      "req_id": "R12345-1",
      "base_url": "https://tesla.wd1.myworkdayjobs.com"
    }
    """
    result = {
        "company_slug": None,
        "wd_version": None,
        "career_site": None,
        "job_title_slug": None,
        "req_id": None,
        "base_url": None,
    }

    # Extract company slug and WD version
    base_match = re.match(r"https?://([^.]+)\.(wd\d+)\.myworkdayjobs\.com", url, re.IGNORECASE)
    if base_match:
        result["company_slug"] = base_match.group(1)
        result["wd_version"] = base_match.group(2)
        result["base_url"] = f"https://{base_match.group(1)}.{base_match.group(2)}.myworkdayjobs.com"

    # Extract job path components
    # Pattern: /en-US/{career_site}/job/{location}/{title}_{req_id}
    path_match = re.search(
        r"/(?:en-US|en_US)/([^/]+)/job/[^/]+/([^/]+?)(?:_([A-Z0-9\-]+))?(?:/apply)?$",
        url
    )
    if path_match:
        result["career_site"] = path_match.group(1)
        result["job_title_slug"] = path_match.group(2)
        result["req_id"] = path_match.group(3)

    return result


def generate_workday_checklist(
    company: str,
    role: str,
    resume_path: str,
    cover_letter_path: str,
    tailored_sections: dict,
    workday_info: dict,
) -> str:
    """
    Generate a step-by-step Workday application checklist with pre-filled values.
    Printed to console before opening the browser — everything ready to paste.
    """
    lines = [
        "═" * 65,
        f"  WORKDAY APPLICATION CHECKLIST",
        f"  {company} | {role}",
        f"  Req ID: {workday_info.get('req_id', 'unknown')}",
        "═" * 65,
        "",
        "DOCUMENTS TO UPLOAD:",
        f"  Resume:       {resume_path}",
        f"  Cover Letter: {cover_letter_path}",
        "",
        "PERSONAL INFO (copy-paste ready):",
        "  Name:         Matthew Wyatt",
        "  Email:        mwyatt9214@gmail.com",
        "  Phone:        703-474-0933",
        "  Address:      Raleigh, NC 27615",
        "  LinkedIn:     https://www.linkedin.com/in/matthewwyatt15",
        "",
        "WORK AUTH:",
        "  Authorized to work in US: YES",
        "  Requires sponsorship:     NO",
        "",
        "EDUCATION:",
        "  Degree: Bachelor's, Mechanical Engineering",
        "  School: University of Virginia | 2014",
        "  Also:   MIT Certificate, Applied Data Science & ML | 2025",
        "",
    ]

    if tailored_sections.get("tailored_summary"):
        lines += [
            "EXECUTIVE SUMMARY (for 'tell us about yourself' fields):",
            "─" * 65,
            tailored_sections["tailored_summary"],
            "─" * 65,
            "",
        ]

    lines += [
        "STANDARD WORKDAY QUESTIONS — SUGGESTED ANSWERS:",
        "",
        "Q: How did you hear about this position?",
        "   → [Select Indeed/LinkedIn/Company Website as applicable]",
        "",
        "Q: Are you willing to relocate?",
        "   → Open to hybrid and relocation for the right opportunity.",
        "",
        "Q: Desired salary?",
        "   → [Research and fill: target $180K–$240K base for Director level]",
        "",
        "Q: Years of engineering leadership experience?",
        "   → 10+ years (Associate → Senior Manager → Manager, Automation Director)",
        "",
        "AFTER SUBMITTING:",
        "  □  Note the application confirmation number in your tracker",
        "  □  Connect with the hiring manager on LinkedIn",
        "  □  Set a 7-day follow-up reminder in Google Calendar",
        "",
        "═" * 65,
    ]

    return "\n".join(lines)


def get_workday_apply_url(job_url: str) -> str:
    """Convert a Workday job listing URL to its direct apply URL."""
    # Workday apply URLs typically end with /apply
    if not job_url.endswith("/apply"):
        return job_url.rstrip("/") + "/apply"
    return job_url
