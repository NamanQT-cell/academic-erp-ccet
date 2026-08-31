"""
app/models/faculty.py
~~~~~~~~~~~~~~~~~~~~~
ORM models for the Faculty & Course Management module.

Tables
──────
  faculty                      →  faculty profiles
  subjects                     →  course curriculum catalogue
  faculty_subject_assignments  →  who teaches what, per semester/batch
"""

from __future__ import annotations

import enum
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, List, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.academic import Course
    from app.models.timetable import Timetable


# =============================================================================
# Python Enum mirrors
# =============================================================================

class FacultyDesignation(str, enum.Enum):
    """Maps to PostgreSQL type ``faculty_designation``"""
    PROFESSOR            = "professor"
    ASSOCIATE_PROFESSOR  = "associate_professor"
    ASSISTANT_PROFESSOR  = "assistant_professor"
    LECTURER             = "lecturer"
    LAB_INSTRUCTOR       = "lab_instructor"
    HOD                  = "hod"


class SubjectType(str, enum.Enum):
    """Maps to PostgreSQL type ``subject_type``"""
    THEORY   = "theory"
    LAB      = "lab"
    PROJECT  = "project"
    SEMINAR  = "seminar"
    ELECTIVE = "elective"


_faculty_designation_pg = Enum(
    FacultyDesignation, name="faculty_designation", create_type=False,
    values_callable=lambda obj: [e.value for e in obj],
)
_subject_type_pg = Enum(
    SubjectType, name="subject_type", create_type=False,
    values_callable=lambda obj: [e.value for e in obj],
)


# =============================================================================
# Faculty
# =============================================================================

class Faculty(Base):
    """ORM model for the ``faculty`` table."""

    __tablename__ = "faculty"

    __table_args__ = (
        UniqueConstraint("faculty_code", name="uq_faculty_code"),
        UniqueConstraint("email",        name="uq_faculty_email"),
        CheckConstraint(
            r"mobile IS NULL OR mobile ~ '^[6-9][0-9]{9}$'",
            name="chk_faculty_mobile",
        ),
        CheckConstraint(
            "max_weekly_hours BETWEEN 1 AND 40",
            name="chk_max_weekly_hours",
        ),
        Index("idx_faculty_dept", "dept_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True,
        default=uuid.uuid4, server_default=func.uuid_generate_v4(),
    )
    dept_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("departments.id", ondelete="RESTRICT", name="fk_faculty_dept"),
        nullable=False,
    )
    faculty_code: Mapped[str] = mapped_column(
        String(20), nullable=False,
        comment="Short unique code e.g. FAC-CSE-01",
    )
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    designation: Mapped[FacultyDesignation] = mapped_column(
        _faculty_designation_pg, nullable=False,
        server_default="assistant_professor",
    )
    specialisation: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    email: Mapped[str] = mapped_column(String(150), nullable=False)
    mobile: Mapped[Optional[str]] = mapped_column(String(15), nullable=True)
    joining_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    max_weekly_hours: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, server_default="18",
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="true",
    )
    photo_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False,
        server_default=func.now(), onupdate=func.now(),
    )

    # Relationships
    timetable_slots: Mapped[List["Timetable"]] = relationship(
        "Timetable", back_populates="faculty", lazy="raise",
        foreign_keys="[Timetable.faculty_id]",
    )
    assignments: Mapped[List["FacultySubjectAssignment"]] = relationship(
        "FacultySubjectAssignment", back_populates="faculty", lazy="raise",
    )

    def __repr__(self) -> str:
        return f"<Faculty code={self.faculty_code!r} name={self.full_name!r}>"


# =============================================================================
# Subject
# =============================================================================

class Subject(Base):
    """ORM model for the ``subjects`` table — the course curriculum catalogue."""

    __tablename__ = "subjects"

    __table_args__ = (
        UniqueConstraint("subject_code", name="uq_subject_code"),
        CheckConstraint("credits BETWEEN 1 AND 6",          name="chk_subject_credits"),
        CheckConstraint("semester_number BETWEEN 1 AND 14", name="chk_subject_sem_num"),
        CheckConstraint("max_internal >= 0",                name="chk_max_internal"),
        CheckConstraint("max_external >= 0",                name="chk_max_external"),
        CheckConstraint("pass_marks > 0",                   name="chk_pass_marks"),
        Index("idx_subjects_course",   "course_id"),
        Index("idx_subjects_semester", "course_id", "semester_number"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True,
        default=uuid.uuid4, server_default=func.uuid_generate_v4(),
    )
    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("courses.id", ondelete="RESTRICT", name="fk_subject_course"),
        nullable=False,
    )
    subject_code: Mapped[str] = mapped_column(String(20), nullable=False)
    subject_name: Mapped[str] = mapped_column(String(150), nullable=False)
    semester_number: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    credits: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="3")
    subject_type: Mapped[SubjectType] = mapped_column(
        _subject_type_pg, nullable=False, server_default="theory",
    )
    max_internal: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, server_default="30",
    )
    max_external: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, server_default="70",
    )
    # max_total is a GENERATED column in PostgreSQL — read-only from ORM
    pass_marks: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, server_default="40",
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="true",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False,
        server_default=func.now(), onupdate=func.now(),
    )

    # Relationships
    timetable_slots: Mapped[List["Timetable"]] = relationship(
        "Timetable", back_populates="subject", lazy="raise",
        foreign_keys="[Timetable.subject_id]",
    )
    assignments: Mapped[List["FacultySubjectAssignment"]] = relationship(
        "FacultySubjectAssignment", back_populates="subject", lazy="raise",
    )

    @property
    def max_total(self) -> Decimal:
        return self.max_internal + self.max_external

    def __repr__(self) -> str:
        return f"<Subject code={self.subject_code!r} name={self.subject_name!r}>"


# =============================================================================
# FacultySubjectAssignment
# =============================================================================

class FacultySubjectAssignment(Base):
    """
    Many-to-many: assigns one faculty member to teach one subject
    for a specific semester and batch.
    """

    __tablename__ = "faculty_subject_assignments"

    __table_args__ = (
        UniqueConstraint(
            "subject_id", "semester_id", "batch_id",
            name="uq_subject_assignment",
        ),
        Index("idx_fsa_faculty",  "faculty_id"),
        Index("idx_fsa_subject",  "subject_id"),
        Index("idx_fsa_semester", "semester_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True,
        default=uuid.uuid4, server_default=func.uuid_generate_v4(),
    )
    faculty_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("faculty.id", ondelete="RESTRICT", name="fk_fsa_faculty"),
        nullable=False,
    )
    subject_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("subjects.id", ondelete="RESTRICT", name="fk_fsa_subject"),
        nullable=False,
    )
    semester_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("semesters.id", ondelete="RESTRICT", name="fk_fsa_semester"),
        nullable=False,
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("batches.id", ondelete="RESTRICT", name="fk_fsa_batch"),
        nullable=False,
    )
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(),
    )

    # Relationships
    faculty: Mapped["Faculty"] = relationship(
        "Faculty", back_populates="assignments", lazy="raise",
    )
    subject: Mapped["Subject"] = relationship(
        "Subject", back_populates="assignments", lazy="raise",
    )

    def __repr__(self) -> str:
        return (
            f"<FacultySubjectAssignment faculty={self.faculty_id!s:.8} "
            f"subject={self.subject_id!s:.8}>"
        )