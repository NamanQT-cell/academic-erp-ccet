"""
app/models/attendance.py
~~~~~~~~~~~~~~~~~~~~~~~~
ORM models for the Attendance module.

Tables
──────
  attendance_records  →  one row per student per subject per date
  attendance_imports  →  tracks bulk CSV upload jobs
"""

from __future__ import annotations

import enum
import uuid
from datetime import date, datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.student import Student


# =============================================================================
# Python Enum mirrors
# =============================================================================

class AttendanceStatus(str, enum.Enum):
    """Maps to PostgreSQL type ``attendance_status``"""
    PRESENT       = "present"
    ABSENT        = "absent"
    LEAVE         = "leave"
    MEDICAL_LEAVE = "medical_leave"


class ImportTaskStatus(str, enum.Enum):
    """Maps to PostgreSQL type ``task_status``"""
    PENDING    = "pending"
    PROCESSING = "processing"
    SUCCESS    = "success"
    FAILED     = "failed"


_attendance_status_pg = Enum(
    AttendanceStatus,
    name="attendance_status",
    create_type=False,   # already created by schema.sql
    values_callable=lambda obj: [e.value for e in obj],
)

_task_status_pg = Enum(
    ImportTaskStatus,
    name="task_status",
    create_type=False,
    values_callable=lambda obj: [e.value for e in obj],
)


# =============================================================================
# AttendanceRecord
# =============================================================================

class AttendanceRecord(Base):
    """
    One row per student per subject per date.
    Unique constraint on (student_id, subject_id, attendance_date)
    prevents duplicate entries.
    """

    __tablename__ = "attendance_records"

    __table_args__ = (
        UniqueConstraint(
            "student_id", "subject_id", "attendance_date",
            name="uq_attendance_entry",
        ),
        Index("idx_att_student_sem", "student_id", "semester_id"),
        Index("idx_att_subject",     "subject_id"),
        Index("idx_att_date",        "attendance_date"),
        Index("idx_att_status",      "status"),
        Index("idx_att_marked_by",   "marked_by"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True,
        default=uuid.uuid4, server_default=func.uuid_generate_v4(),
    )

    student_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("students.id", ondelete="CASCADE", name="fk_att_student"),
        nullable=False,
    )

    semester_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("semesters.id", ondelete="RESTRICT", name="fk_att_semester"),
        nullable=False,
    )

    # subject_id is a real FK to subjects table
    subject_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("subjects.id", ondelete="RESTRICT", name="fk_att_subject"),
        nullable=False,
    )

    # marked_by is a real FK to faculty table
    marked_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("faculty.id", ondelete="RESTRICT", name="fk_att_faculty"),
        nullable=False,
    )

    attendance_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[AttendanceStatus] = mapped_column(
        _attendance_status_pg, nullable=False
    )

    # Correction tracking
    is_corrected: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
    correction_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    corrected_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("faculty.id", ondelete="SET NULL", name="fk_att_corrected_by"),
        nullable=True,
    )
    corrected_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False,
        server_default=func.now(), onupdate=func.now(),
    )

    # Relationship
    student: Mapped["Student"] = relationship(
        "Student",
        back_populates="attendance_records",
        lazy="raise",
        foreign_keys=[student_id],
    )

    def __repr__(self) -> str:
        return (
            f"<AttendanceRecord student={self.student_id!s:.8} "
            f"date={self.attendance_date} status={self.status.value!r}>"
        )


# =============================================================================
# AttendanceImport  (CSV bulk upload job tracker)
# =============================================================================

class AttendanceImport(Base):
    """Tracks the progress of bulk CSV attendance uploads."""

    __tablename__ = "attendance_imports"

    __table_args__ = (
        UniqueConstraint("task_id", name="uq_import_task_id"),
        Index("idx_att_import_status",   "status"),
        Index("idx_att_import_uploader", "uploaded_by"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True,
        default=uuid.uuid4, server_default=func.uuid_generate_v4(),
    )
    task_id: Mapped[str] = mapped_column(String(100), nullable=False)
    uploaded_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("faculty.id", ondelete="RESTRICT", name="fk_import_faculty"),
        nullable=False,
    )
    semester_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("semesters.id", ondelete="RESTRICT", name="fk_import_semester"),
        nullable=False,
    )
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)

    total_rows: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    processed_rows: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    success_rows: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    error_rows: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")

    status: Mapped[ImportTaskStatus] = mapped_column(
        _task_status_pg, nullable=False, server_default="pending"
    )
    error_detail: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    started_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    def __repr__(self) -> str:
        return (
            f"<AttendanceImport task={self.task_id!r} "
            f"status={self.status.value!r} "
            f"success={self.success_rows}/{self.total_rows}>"
        )