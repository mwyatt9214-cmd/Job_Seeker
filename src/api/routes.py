"""
Job_Seeker FastAPI application.

Endpoints:
  POST /api/applications             - Log a new application
  GET  /api/applications             - List all applications (filterable)
  GET  /api/applications/{id}        - Application detail with events + contacts
  PATCH /api/applications/{id}/status - Update status
  POST /api/applications/{id}/events - Log a new event
  GET  /api/pipeline                 - Pipeline summary (counts by status)

  POST /api/tailor                   - Kick off tailoring pipeline for a new role
  GET  /api/workday/checklist/{id}   - Generate Workday checklist for an application
"""
import uuid
from datetime import date, datetime
from pathlib import Path
from typing import Optional, List
from fastapi import FastAPI, HTTPException, Depends, Query
from fastapi.responses import PlainTextResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from pydantic import BaseModel

from src.models.application import Application, Contact, ApplicationEvent, Base
from src.utils.database import get_db_session, engine
from src.utils.workday_helper import (
    generate_workday_checklist, detect_workday, parse_workday_url
)
from src.services.tailor_service import run_tailoring_pipeline

# Create tables on startup (migrations handle schema in production)
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Job_Seeker",
    description="Matthew Wyatt's personal job search tracker",
    version="1.0.0",
)

_STATIC_DIR = Path(__file__).parent.parent / "static"
app.mount("/static", StaticFiles(directory=str(_STATIC_DIR)), name="static")


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def dashboard():
    """Serve the job search dashboard."""
    return (_STATIC_DIR / "index.html").read_text()


# ─── Pydantic schemas ─────────────────────────────────────────────────────────

class ApplicationCreate(BaseModel):
    company: str
    role: str
    job_url: Optional[str] = None
    source: str = "other"
    status: str = "applied"
    sector: Optional[str] = None
    applied_date: Optional[date] = None
    resume_path: Optional[str] = None
    cover_letter_path: Optional[str] = None
    workday_company_id: Optional[str] = None
    workday_job_id: Optional[str] = None
    comp_range_low: Optional[str] = None
    comp_range_high: Optional[str] = None
    notes: Optional[str] = None


class StatusUpdate(BaseModel):
    status: str
    notes: Optional[str] = None


class EventCreate(BaseModel):
    event_type: str
    notes: Optional[str] = None
    calendar_event_id: Optional[str] = None
    gmail_message_id: Optional[str] = None


class TailorRequest(BaseModel):
    company: str
    role: str
    job_url: Optional[str] = None
    jd_text: str
    applied_date: Optional[date] = None


# ─── Applications ─────────────────────────────────────────────────────────────

@app.post("/api/applications", status_code=201)
def create_application(payload: ApplicationCreate, db: Session = Depends(get_db_session)):
    """Log a new job application."""
    app_obj = Application(**payload.model_dump(exclude_none=True))

    # Auto-detect Workday from URL if not already set
    if payload.job_url and detect_workday(payload.job_url):
        wd_info = parse_workday_url(payload.job_url)
        if not app_obj.workday_company_id:
            app_obj.workday_company_id = wd_info.get("company_slug")
        if not app_obj.workday_job_id:
            app_obj.workday_job_id = wd_info.get("req_id")

    db.add(app_obj)
    db.flush()

    # Auto-log submission event
    event = ApplicationEvent(
        application_id=app_obj.id,
        event_type="application_submitted",
        notes=f"Applied via {payload.source}",
    )
    db.add(event)

    return {"id": str(app_obj.id), "output_folder": app_obj.output_folder}


@app.get("/api/applications")
def list_applications(
    status: Optional[str] = Query(None),
    source: Optional[str] = Query(None),
    sector: Optional[str] = Query(None),
    is_workday: Optional[bool] = Query(None),
    db: Session = Depends(get_db_session),
):
    """List applications with optional filters."""
    q = db.query(Application)
    if status:
        q = q.filter(Application.status == status)
    if source:
        q = q.filter(Application.source == source)
    if sector:
        q = q.filter(Application.sector == sector)
    if is_workday is True:
        q = q.filter(Application.workday_company_id.isnot(None))
    if is_workday is False:
        q = q.filter(Application.workday_company_id.is_(None))

    apps = q.order_by(Application.last_activity.desc()).all()

    return [
        {
            "id": str(a.id),
            "company": a.company,
            "role": a.role,
            "status": a.status,
            "source": a.source,
            "sector": a.sector,
            "applied_date": a.applied_date.isoformat() if a.applied_date else None,
            "last_activity": a.last_activity.isoformat() if a.last_activity else None,
            "is_workday": bool(a.workday_company_id),
            "output_folder": a.output_folder,
        }
        for a in apps
    ]


@app.get("/api/applications/{app_id}")
def get_application(app_id: str, db: Session = Depends(get_db_session)):
    """Get full application detail including events and contacts."""
    a = db.query(Application).filter(Application.id == uuid.UUID(app_id)).first()
    if not a:
        raise HTTPException(status_code=404, detail="Application not found")

    return {
        "id": str(a.id),
        "company": a.company,
        "role": a.role,
        "job_url": a.job_url,
        "source": a.source,
        "status": a.status,
        "sector": a.sector,
        "applied_date": a.applied_date.isoformat() if a.applied_date else None,
        "last_activity": a.last_activity.isoformat() if a.last_activity else None,
        "resume_path": a.resume_path,
        "cover_letter_path": a.cover_letter_path,
        "workday_company_id": a.workday_company_id,
        "workday_job_id": a.workday_job_id,
        "comp_range_low": a.comp_range_low,
        "comp_range_high": a.comp_range_high,
        "notes": a.notes,
        "output_folder": a.output_folder,
        "events": [
            {
                "id": str(e.id),
                "event_type": e.event_type,
                "event_date": e.event_date.isoformat(),
                "notes": e.notes,
                "calendar_event_id": e.calendar_event_id,
            }
            for e in a.events
        ],
        "contacts": [
            {
                "id": str(c.id),
                "name": c.name,
                "title": c.title,
                "email": c.email,
                "linkedin_url": c.linkedin_url,
            }
            for c in a.contacts
        ],
    }


@app.patch("/api/applications/{app_id}/status")
def update_status(app_id: str, payload: StatusUpdate, db: Session = Depends(get_db_session)):
    """Update application status and log a status_update event."""
    a = db.query(Application).filter(Application.id == uuid.UUID(app_id)).first()
    if not a:
        raise HTTPException(status_code=404, detail="Application not found")

    old_status = a.status
    a.status = payload.status

    event = ApplicationEvent(
        application_id=a.id,
        event_type="status_update",
        notes=f"{old_status} → {payload.status}" + (f": {payload.notes}" if payload.notes else ""),
    )
    db.add(event)

    return {"id": str(a.id), "status": a.status}


@app.post("/api/applications/{app_id}/events", status_code=201)
def add_event(app_id: str, payload: EventCreate, db: Session = Depends(get_db_session)):
    """Log a new event on an application."""
    a = db.query(Application).filter(Application.id == uuid.UUID(app_id)).first()
    if not a:
        raise HTTPException(status_code=404, detail="Application not found")

    event = ApplicationEvent(application_id=a.id, **payload.model_dump(exclude_none=True))
    db.add(event)
    db.flush()

    return {"id": str(event.id), "event_type": event.event_type}


# ─── Pipeline summary ─────────────────────────────────────────────────────────

@app.get("/api/pipeline")
def pipeline_summary(db: Session = Depends(get_db_session)):
    """Return counts by status — your at-a-glance pipeline health."""
    apps = db.query(Application).all()
    counts: dict = {}
    stale = []
    now = datetime.utcnow()

    for a in apps:
        counts[a.status] = counts.get(a.status, 0) + 1
        # Flag applications with no activity in 10+ days
        if a.last_activity and (now - a.last_activity.replace(tzinfo=None)).days >= 10:
            if a.status not in ("rejected", "withdrawn", "accepted"):
                stale.append({
                    "id": str(a.id),
                    "company": a.company,
                    "role": a.role,
                    "status": a.status,
                    "days_inactive": (now - a.last_activity.replace(tzinfo=None)).days,
                })

    return {
        "total": len(apps),
        "by_status": counts,
        "stale_applications": sorted(stale, key=lambda x: -x["days_inactive"]),
    }


# ─── Tailoring ────────────────────────────────────────────────────────────────

@app.post("/api/tailor")
async def tailor_application(payload: TailorRequest):
    """
    Run the full tailoring pipeline for a job.
    Returns paths to generated documents and JD analysis.
    Does NOT write .docx files yet — call /api/tailor/docx to generate Word docs.
    """
    result = await run_tailoring_pipeline(
        company=payload.company,
        role=payload.role,
        jd_text=payload.jd_text,
        applied_date=payload.applied_date,
    )
    return result


# ─── Workday helpers ──────────────────────────────────────────────────────────

@app.get("/api/workday/checklist/{app_id}", response_class=PlainTextResponse)
def workday_checklist(app_id: str, db: Session = Depends(get_db_session)):
    """
    Generate a pre-filled Workday application checklist for a given application.
    Returns plain text — print this before opening your browser.
    """
    a = db.query(Application).filter(Application.id == uuid.UUID(app_id)).first()
    if not a:
        raise HTTPException(status_code=404, detail="Application not found")

    wd_info = parse_workday_url(a.job_url or "")
    checklist = generate_workday_checklist(
        company=a.company,
        role=a.role,
        resume_path=a.resume_path or "(not yet tailored)",
        cover_letter_path=a.cover_letter_path or "(not yet tailored)",
        tailored_sections={},
        workday_info=wd_info,
    )
    return checklist


@app.get("/api/workday/companies")
def list_workday_companies():
    """List known Workday employer slugs for major manufacturing/energy companies."""
    from src.utils.workday_helper import KNOWN_WORKDAY_EMPLOYERS
    return KNOWN_WORKDAY_EMPLOYERS


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("src.api.routes:app", host="0.0.0.0", port=8000, reload=True)
