"""Relational models for candidate profiles, jobs and applications."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from careerdemon.database.base import Base, TimestampMixin


class CandidateProfile(TimestampMixin, Base):
    """A candidate's canonical profile used for job matching and applications."""

    __tablename__ = "candidate_profiles"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    email: Mapped[str | None] = mapped_column(String(320), unique=True)
    headline: Mapped[str | None] = mapped_column(String(240))
    profile_summary: Mapped[str | None] = mapped_column(Text)
    master_resume_text: Mapped[str | None] = mapped_column(Text)
    target_roles: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    preferred_countries: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    preferred_work_modes: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    experience: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)
    education: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)
    projects: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)

    skills: Mapped[list["CandidateSkill"]] = relationship(
        back_populates="candidate", cascade="all, delete-orphan"
    )
    applications: Mapped[list["Application"]] = relationship(back_populates="candidate")


class Company(TimestampMixin, Base):
    """A hiring company and its canonical identity."""

    __tablename__ = "companies"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(240), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(240), nullable=False, unique=True)
    website_url: Mapped[str | None] = mapped_column(String(2048))
    careers_url: Mapped[str | None] = mapped_column(String(2048))
    headquarters: Mapped[str | None] = mapped_column(String(240))
    description: Mapped[str | None] = mapped_column(Text)

    jobs: Mapped[list["JobPosting"]] = relationship(back_populates="company")


class JobSource(TimestampMixin, Base):
    """A permitted source connector such as a public ATS feed or career page."""

    __tablename__ = "job_sources"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)
    source_type: Mapped[str] = mapped_column(String(40), nullable=False)
    base_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    terms_url: Mapped[str | None] = mapped_column(String(2048))
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    jobs: Mapped[list["JobPosting"]] = relationship(back_populates="source")


class DiscoverySource(TimestampMixin, Base):
    """A saved public ATS board configuration for repeatable discovery syncs."""

    __tablename__ = "discovery_sources"
    __table_args__ = (
        UniqueConstraint("provider", "board_id", name="uq_discovery_provider_board"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    provider: Mapped[str] = mapped_column(String(20), nullable=False)
    company_name: Mapped[str] = mapped_column(String(240), nullable=False)
    board_id: Mapped[str] = mapped_column(String(180), nullable=False)
    country: Mapped[str | None] = mapped_column(String(120))
    company_website_url: Mapped[str | None] = mapped_column(String(2048))
    careers_url: Mapped[str | None] = mapped_column(String(2048))
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_sync_error: Mapped[str | None] = mapped_column(String(120))


class BoardDiscoveryCandidate(TimestampMixin, Base):
    """A public ATS board candidate awaiting explicit review and promotion."""

    __tablename__ = "board_discovery_candidates"
    __table_args__ = (
        UniqueConstraint("provider", "board_id", name="uq_board_candidate_provider_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    company_name: Mapped[str] = mapped_column(String(240), nullable=False)
    provider: Mapped[str] = mapped_column(String(20), nullable=False)
    board_id: Mapped[str] = mapped_column(String(180), nullable=False)
    board_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    careers_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    company_website_url: Mapped[str | None] = mapped_column(String(2048))
    country: Mapped[str | None] = mapped_column(String(120))
    evidence_excerpt: Mapped[str] = mapped_column(Text, nullable=False)
    verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    verification_http_status: Mapped[int | None] = mapped_column(Integer)
    discovered_job_count: Mapped[int | None] = mapped_column(Integer)
    verification_note: Mapped[str] = mapped_column(String(240), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")


class RecruiterContact(TimestampMixin, Base):
    """A contact explicitly published in a job description, with evidence provenance."""

    __tablename__ = "recruiter_contacts"
    __table_args__ = (
        UniqueConstraint("job_id", "email", name="uq_recruiter_contact_job_email"),
        Index("ix_recruiter_contacts_email", "email"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("job_postings.id", ondelete="CASCADE"), nullable=False
    )
    contact_name: Mapped[str | None] = mapped_column(String(160))
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    contact_type: Mapped[str] = mapped_column(String(60), nullable=False)
    confidence: Mapped[str] = mapped_column(String(20), nullable=False)
    source_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    evidence_excerpt: Mapped[str] = mapped_column(Text, nullable=False)
    job: Mapped["JobPosting"] = relationship()


class Skill(TimestampMixin, Base):
    """A normalized skill vocabulary shared by candidates and job postings."""

    __tablename__ = "skills"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    normalized_name: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)


class CandidateSkill(Base):
    """Association between a candidate and a skill, including proficiency."""

    __tablename__ = "candidate_skills"

    candidate_profile_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("candidate_profiles.id", ondelete="CASCADE"), primary_key=True
    )
    skill_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("skills.id", ondelete="RESTRICT"), primary_key=True
    )
    proficiency_level: Mapped[str | None] = mapped_column(String(40))
    years_experience: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))

    candidate: Mapped[CandidateProfile] = relationship(back_populates="skills")
    skill: Mapped[Skill] = relationship()


class JobPosting(TimestampMixin, Base):
    """A discovered job with source provenance and verification timestamps."""

    __tablename__ = "job_postings"
    __table_args__ = (
        UniqueConstraint("source_id", "external_id", name="uq_job_source_external_id"),
        Index("ix_job_postings_country_work_mode", "country", "work_mode"),
        Index("ix_job_postings_status_posted_at", "status", "posted_at"),
        Index("ix_job_postings_company_id", "company_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="SET NULL")
    )
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("job_sources.id", ondelete="SET NULL")
    )
    external_id: Mapped[str | None] = mapped_column(String(240))
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description_text: Mapped[str | None] = mapped_column(Text)
    canonical_url: Mapped[str] = mapped_column(String(2048), nullable=False, unique=True)
    application_url: Mapped[str | None] = mapped_column(String(2048))
    location: Mapped[str | None] = mapped_column(String(300))
    country: Mapped[str | None] = mapped_column(String(120))
    work_mode: Mapped[str | None] = mapped_column(String(40))
    employment_type: Mapped[str | None] = mapped_column(String(60))
    experience_min_years: Mapped[float | None] = mapped_column(Float)
    experience_max_years: Mapped[float | None] = mapped_column(Float)
    salary_min: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    salary_max: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    salary_currency: Mapped[str | None] = mapped_column(String(3))
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="active")
    verification_status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    verification_http_status: Mapped[int | None] = mapped_column(Integer)
    verification_note: Mapped[str | None] = mapped_column(Text)
    verification_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    raw_payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)

    company: Mapped[Company | None] = relationship(back_populates="jobs")
    source: Mapped[JobSource | None] = relationship(back_populates="jobs")
    applications: Mapped[list["Application"]] = relationship(back_populates="job")
    skills: Mapped[list["JobSkill"]] = relationship(cascade="all, delete-orphan")


class JobSkill(Base):
    """Association between a job and one of its required or preferred skills."""

    __tablename__ = "job_skills"

    job_posting_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("job_postings.id", ondelete="CASCADE"), primary_key=True
    )
    skill_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("skills.id", ondelete="RESTRICT"), primary_key=True
    )
    is_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    skill: Mapped[Skill] = relationship()


class Application(TimestampMixin, Base):
    """A candidate's application state for a unique job posting."""

    __tablename__ = "applications"
    __table_args__ = (
        UniqueConstraint(
            "candidate_profile_id", "job_posting_id", name="uq_application_candidate_job"
        ),
        Index("ix_applications_status", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    candidate_profile_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("candidate_profiles.id", ondelete="CASCADE"), nullable=False
    )
    job_posting_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("job_postings.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="saved")
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    application_url: Mapped[str | None] = mapped_column(String(2048))
    tailored_resume_text: Mapped[str | None] = mapped_column(Text)
    cover_letter_text: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)

    candidate: Mapped[CandidateProfile] = relationship(back_populates="applications")
    job: Mapped[JobPosting] = relationship(back_populates="applications")
    materials: Mapped[list["ApplicationMaterial"]] = relationship(
        back_populates="application", cascade="all, delete-orphan"
    )
    status_events: Mapped[list["ApplicationStatusEvent"]] = relationship(
        back_populates="application", cascade="all, delete-orphan",
        order_by="ApplicationStatusEvent.changed_at",
    )


class ApplicationStatusEvent(TimestampMixin, Base):
    """Append-only record of a candidate-visible application status change."""

    __tablename__ = "application_status_events"
    __table_args__ = (
        Index("ix_application_status_events_application_changed", "application_id", "changed_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    application_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("applications.id", ondelete="CASCADE"), nullable=False
    )
    from_status: Mapped[str | None] = mapped_column(String(40))
    to_status: Mapped[str] = mapped_column(String(40), nullable=False)
    changed_by: Mapped[str] = mapped_column(String(40), nullable=False, default="candidate")
    note: Mapped[str | None] = mapped_column(Text)
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    application: Mapped["Application"] = relationship(back_populates="status_events")


class ApplicationMaterial(TimestampMixin, Base):
    """A human-approved answer or recruiter message attached to an application."""

    __tablename__ = "application_materials"
    __table_args__ = (
        Index("ix_application_materials_application_created", "application_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    application_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("applications.id", ondelete="CASCADE"), nullable=False
    )
    material_type: Mapped[str] = mapped_column(String(40), nullable=False)
    content: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    approved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    application: Mapped["Application"] = relationship(back_populates="materials")
