# Job_Seeker

> Matthew Wyatt's personal job search system.
> Targets Director/VP Engineering roles in manufacturing, robotics, automation, and renewable energy.

---

## Quick Start

```bash
cd Job_Seeker
bash scripts/setup.sh
source .venv/bin/activate
cp .env.example .env          # fill in ANTHROPIC_API_KEY
docker compose up -d db redis  # start Postgres + Redis
alembic upgrade head            # create tables
python src/main.py              # start API on :8000
```

---

## Workflow

```
Discover → Tailor → Apply → Track → Iterate
```

### 1. Discover

Sources searched each session (or via Cowork automation):

| Source       | Method                          | MCP / Tool         |
|--------------|---------------------------------|--------------------|
| Indeed       | `search_jobs` structured API    | Indeed MCP         |
| LinkedIn     | Web search queries              | `web_search`       |
| ZipRecruiter | Web search + `web_fetch`        | `web_search`       |
| Gmail        | `gmail_search_messages`         | Gmail MCP          |

**Target titles searched:**
- Director of Engineering / Manufacturing Engineering
- Director of Automation / Industrial Automation
- VP of Engineering / VP Manufacturing
- Director of Digital Manufacturing / Industry 4.0
- Director of Robotics

**Target sectors:** Automotive, EV, Aerospace, Consumer Electronics, Semiconductor,
Renewable Energy (solar/wind/battery), Industrial Automation, Advanced Manufacturing

**Deprioritized (not excluded):** Pharma, biotech, life sciences, medical devices

---

### 2. Tailor

For every role you decide to pursue:

```bash
# Via API
curl -X POST http://localhost:8000/api/tailor \
  -H "Content-Type: application/json" \
  -d '{
    "company": "Siemens Energy",
    "role": "Director of Manufacturing Engineering",
    "jd_text": "...",
    "applied_date": "2026-04-04"
  }'
```

**Output folder pattern:**
```
outputs/{company_slug}_{role_slug}_{YYYYMMDD}/
├── resume_{company_slug}.docx
├── cover_letter_{company_slug}.docx
└── job_analysis.json
```

All documents stay within the `Job_Seeker/` git project. The `outputs/` directory
is gitignored for privacy but backed up locally.

---

### 3. Apply

#### Standard applications
Log immediately after submitting:
```bash
curl -X POST http://localhost:8000/api/applications \
  -H "Content-Type: application/json" \
  -d '{
    "company": "Siemens Energy",
    "role": "Director of Manufacturing Engineering",
    "job_url": "https://siemens.wd3.myworkdayjobs.com/...",
    "source": "linkedin",
    "status": "applied",
    "sector": "renewable_energy",
    "applied_date": "2026-04-04",
    "resume_path": "outputs/siemens_energy_director_20260404/resume_siemens_energy.docx",
    "cover_letter_path": "outputs/siemens_energy_director_20260404/cover_letter_siemens_energy.docx"
  }'
```

#### Workday applications (faster path)

Workday is used by Tesla, Siemens, GE, Honeywell, Rockwell, and many others.

**Before opening the browser:**
```bash
# Get your pre-filled checklist (print this first)
curl http://localhost:8000/api/workday/checklist/{application_id}
```

**In Claude (with Claude in Chrome):**
1. Paste the Workday URL into Claude
2. Ask: *"Help me navigate this Workday application — I've already prepared my documents"*
3. Claude navigates, you confirm each field before it's filled
4. You click the final Submit button

**Workday URL detection is automatic** — the system recognizes
`{company}.wd{N}.myworkdayjobs.com` URLs and extracts company slug + req ID.

---

### 4. Track

#### Pipeline view
```bash
curl http://localhost:8000/api/pipeline
```
Returns counts by status + any applications stale for 10+ days.

#### Status flow
```
discovered → tailoring → applied → screening → phone_screen → interview → final_round → offer → accepted
                                                                                              ↘ rejected
```

#### Update status
```bash
curl -X PATCH http://localhost:8000/api/applications/{id}/status \
  -d '{"status": "phone_screen", "notes": "30min with Sarah - HR"}'
```

#### Log events
```bash
curl -X POST http://localhost:8000/api/applications/{id}/events \
  -d '{"event_type": "interview_scheduled", "notes": "Panel - April 12 2pm ET", "calendar_event_id": "gcal_xxx"}'
```

---

### 5. Iterate

**Weekly review** (run in Claude or via Cowork):
- `GET /api/pipeline` — check stale applications
- Gmail MCP scan for any missed recruiter emails
- Draft follow-ups for applications >7 days with no response

**Interview prep** (ask Claude):
> "Prep me for my interview at [Company] for the [Role]. Here's the JD: [paste]
> and here's what I know about the company: [paste or let Claude search]."

**Cowork automations (recommended):**
- Daily: scan Gmail + Indeed for new alerts → summary email
- Weekly: pull pipeline from API → flag stale apps → draft follow-ups
- Post-interview: 24h after calendar event → draft thank-you in Gmail

---

## Project Structure

```
Job_Seeker/
├── src/
│   ├── main.py                         # FastAPI entry point
│   ├── api/
│   │   └── routes.py                   # All API endpoints
│   ├── models/
│   │   └── application.py              # SQLAlchemy models
│   ├── services/
│   │   ├── discovery_service.py        # Job discovery + evaluation
│   │   └── tailor_service.py           # Resume/cover letter tailoring
│   └── utils/
│       ├── database.py                 # DB session management
│       └── workday_helper.py           # Workday URL parsing + checklists
├── alembic/
│   ├── env.py
│   └── versions/                       # Migration files
├── outputs/                            # Tailored documents (gitignored)
│   └── {company}_{role}_{date}/
│       ├── resume_{company}.docx
│       ├── cover_letter_{company}.docx
│       └── job_analysis.json
├── tests/
├── docker-compose.yml                  # App + Postgres + Redis
├── requirements.txt
└── .env.example
```

---

## Integrations

| Integration          | MCP URL                              | Used For                          |
|----------------------|--------------------------------------|-----------------------------------|
| Indeed MCP           | `https://mcp.indeed.com/claude/mcp`  | `search_jobs`, `get_job_details`, `get_company_data` |
| Gmail MCP            | `https://gmail.mcp.claude.com/mcp`   | Job alert monitoring, recruiter outreach, draft follow-ups |
| Google Calendar MCP  | `https://gcal.mcp.claude.com/mcp`    | Interview scheduling, follow-up reminders |
| Claude API           | `https://api.anthropic.com/v1/messages` | JD analysis, resume tailoring, cover letters |
| Claude in Chrome     | Browser extension                    | Workday form navigation assistance |
| LinkedIn             | Web search (`site:linkedin.com/jobs`) | Job discovery |
| ZipRecruiter         | Web search + web_fetch               | Job discovery |
