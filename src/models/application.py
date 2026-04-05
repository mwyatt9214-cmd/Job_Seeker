"""
SQLAlchemy models for Job_Seeker application tracking.
"""
import uuid
from datetime import datetime, date
from sqlalchemy import (
    Column, String, Text, Date, DateTime, ForeignKey, Enum, func
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship, DeclarativeBase


class Base(DeclarativeBase):
    pass


class Application(Base):
    """A single job application."""
    __tablename__ = "applications"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company = Column(String(255), nullable=False)
    role = Column(String(255), nullable=False)
    job_url = Column(Text)
    source = Column(
        Enum("indeed", "linkedin", "ziprecruiter", "gmail_referral",
             "company_site", "referral", "other", name="job_source"),
        nullable=False,
        default="other"
    )
    status = Column(
        Enum(
            "discovered",    # found but not yet decided to apply
            "tailoring",     # resume/cover letter being customized
            "applied",       # submitted
            "screening",     # initial HR/recruiter screen
            "phone_screen",
            "interview",
            "final_round",
            "offer",
            "accepted",
            "rejected",
            "withdrawn",
            name="app_status"
        ),
        nullable=False,
        default="discovered"
    )
    # Sectors of interest for filtering/analytics
    sector = Column(
        Enum(
            "automotive", "aerospace", "consumer_electronics",
            "renewable_energy", "industrial_automation", "semiconductor",
            "food_beverage", "mining_materials", "startup", "other",
            name="sector_type"
        ),
        nullable=True
    )
    applied_date = Column(Date, nullable=True)
    last_activity = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Document paths — relative to project root
    resume_path = Column(Text)          # e.g. outputs/acme_corp_dir_eng_20260404/resume.docx
    cover_letter_path = Column(Text)    # e.g. outputs/acme_corp_dir_eng_20260404/cover_letter.docx

    # Workday-specific fields
    workday_company_id = Column(String(255))   # e.g. "acme" in acme.wd5.myworkdayjobs.com
    workday_job_id = Column(String(255))       # Workday internal requisition ID

    # Compensation
    comp_range_low = Column(String(50))
    comp_range_high = Column(String(50))

    notes = Column(Text)

    # Relationships
    contacts = relationship("Contact", back_populates="application", cascade="all, delete-orphan")
    events = relationship("ApplicationEvent", back_populates="application",
                          cascade="all, delete-orphan", order_by="ApplicationEvent.event_date")

    @property
    def output_folder(self) -> str:
        """Canonical folder name for this application's documents."""
        slug = (
            self.company.lower()
            .replace(" ", "_")
            .replace(",", "")
            .replace(".", "")
            .replace("/", "_")
        )
        role_slug = (
            self.role.lower()
            .replace(" ", "_")
            .replace(",", "")[:30]
        )
        date_str = (self.applied_date or date.today()).strftime("%Y%m%d")
        return f"outputs/{slug}_{role_slug}_{date_str}"

    def __repr__(self) -> str:
        return f"<Application {self.company} | {self.role} | {self.status}>"


class Contact(Base):
    """A recruiter or hiring manager contact for an application."""
    __tablename__ = "contacts"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    application_id = Column(UUID(as_uuid=True), ForeignKey("applications.id"), nullable=False)
    name = Column(String(255))
    title = Column(String(255))
    email = Column(String(255))
    linkedin_url = Column(Text)
    phone = Column(String(50))
    notes = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    application = relationship("Application", back_populates="contacts")


class ApplicationEvent(Base):
    """
    A timestamped event in the application lifecycle.
    Covers emails received, interviews scheduled, offers, rejections, etc.
    """
    __tablename__ = "events"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    application_id = Column(UUID(as_uuid=True), ForeignKey("applications.id"), nullable=False)
    event_type = Column(
        Enum(
            "application_submitted",
            "email_received",
            "recruiter_outreach",
            "interview_scheduled",
            "interview_completed",
            "offer_received",
            "offer_accepted",
            "rejection",
            "follow_up_sent",
            "status_update",
            "note",
            name="event_type"
        ),
        nullable=False
    )
    event_date = Column(DateTime(timezone=True), server_default=func.now())
    notes = Column(Text)
    calendar_event_id = Column(String(255))  # Google Calendar event ID
    gmail_message_id = Column(String(255))   # Gmail message ID if from email
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    application = relationship("Application", back_populates="events")
