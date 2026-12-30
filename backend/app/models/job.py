"""Job and processing models."""

import enum
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Enum, ForeignKey, Index, String, Text, func, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID

from app.database import JSON_TYPE, Base


class JobStatus(str, enum.Enum):
    PENDING = "pending"
    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class JobType(str, enum.Enum):
    IMAGE = "image"
    AUDIO = "audio"
    HYBRID = "hybrid"


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True)

    # Input
    job_type: Mapped[JobType] = mapped_column(Enum(JobType, native_enum=False), nullable=False)
    status: Mapped[JobStatus] = mapped_column(Enum(JobStatus, native_enum=False), default=JobStatus.PENDING, nullable=False)

    original_filename: Mapped[str] = mapped_column(String(500), nullable=False)
    original_file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    original_content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    input_storage_key: Mapped[str] = mapped_column(String(500), nullable=False)  # S3/local key

    # Processing options (JSON for flexibility)
    options: Mapped[dict] = mapped_column(JSON_TYPE, default=dict, nullable=False)

    # Progress tracking
    progress: Mapped[int] = mapped_column(Integer, default=0, nullable=False)  # 0-100
    current_step: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    steps_completed: Mapped[list[str]] = mapped_column(JSON_TYPE, default=list, nullable=False)
    logs: Mapped[list[str]] = mapped_column(JSON_TYPE, default=list, nullable=False)

    # Output
    output_pdf_storage_key: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    output_xml_storage_key: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    output_pdf_size: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    output_xml_size: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    page_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    duration_seconds: Mapped[Optional[float]] = mapped_column(nullable=True)

    # Engine info
    omr_engine_used: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    audio_engine_used: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

    # Errors
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    error_traceback: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)  # auto-cleanup

    # Relationships
    user: Mapped[Optional["User"]] = relationship("User", back_populates="jobs", lazy="selectin")
    corrections: Mapped[list["Correction"]] = relationship("Correction", back_populates="job", lazy="selectin")

    __table_args__ = (
        Index("ix_jobs_user_status", "user_id", "status"),
        Index("ix_jobs_status_created", "status", "created_at"),
        Index("ix_jobs_expires", "expires_at"),
    )

    def __repr__(self) -> str:
        return f"<Job(id={self.id}, type={self.job_type.value}, status={self.status.value})>"


class Correction(Base):
    __tablename__ = "corrections"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True, nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)

    # The correction data
    original_xml: Mapped[str] = mapped_column(Text, nullable=False)  # MusicXML before correction
    corrected_xml: Mapped[str] = mapped_column(Text, nullable=False)  # MusicXML after correction
    diff_summary: Mapped[dict] = mapped_column(JSON_TYPE, default=dict, nullable=False)  # structured diff

    # Metadata
    measure_numbers: Mapped[list[int]] = mapped_column(JSON_TYPE, default=list, nullable=False)
    correction_types: Mapped[list[str]] = mapped_column(JSON_TYPE, default=list, nullable=False)  # pitch, rhythm, articulation, etc.
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # For training data (opt-in)
    consent_for_training: Mapped[bool] = mapped_column(default=False, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    # Relationships
    job: Mapped["Job"] = relationship("Job", back_populates="corrections", lazy="selectin")
    user: Mapped["User"] = relationship("User", back_populates="corrections", lazy="selectin")

    __table_args__ = (
        Index("ix_corrections_job_user", "job_id", "user_id"),
        Index("ix_corrections_training", "consent_for_training"),
    )