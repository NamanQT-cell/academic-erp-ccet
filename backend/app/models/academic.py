"""
app/models/academic.py
~~~~~~~~~~~~~~~~~~~~~~
ORM models for the academic-structure tables:

  Department  →  departments
  Course      →  courses
  Batch       →  batches
  Semester    →  semesters

These are the backbone of the ERP.  Every student, timetable slot,
fee structure, and attendance record links back to one of these four tables.

Import order matters
────────────────────
This file must be imported (directly or via app/models/__init__.py) before
any mapper that references "Department", "Batch", or "Semester" as a string
relationship target is first used.  __init__.py handles this.
"""

from __future__ import annotations

import enum
import uuid
from datetime import date, datetime
from typing import TYPE_CHECKING, List, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.student import Student


# =============================================================================
# Python enum mirrors
# =============================================================================

class DegreeType(str, enum.Enum):
    """Maps to PostgreSQL type ``degree_type``"""
    BTECH   = "b.tech"
    BSC     = "b.sc"
    BCOM    = "b.com"
    BA      = "b.a"
    MTECH   = "m.tech"
    MSC     = "m.sc"
    MCOM    = "m.com"
    MA      = "m.a"
    MBA     = "mba"
    MCA     = "mca"
    BCA     = "bca"
    DIPLOMA = "diploma"
    PHD     = "phd"


_degree_type_pg = Enum(
    DegreeType,
    name="degree_type",
    create_type=False,   # already created by schema.sql
    values_callable=lambda obj: [e.value for e in obj],
)



# =============================================================================
# Department
# =============================================================================

class Department(Base):
    """ORM model for the ``departments`` table."""

    __tablename__ = "departments"

    __table_args__ = (
        UniqueConstraint("dept_code", name="uq_dept_code"),
        UniqueConstraint("dept_name", name="uq_dept_name"),
        CheckConstraint("dept_code = UPPER(dept_code)", name="chk_dept_code_upper"),
        CheckConstraint(
            "established_year IS NULL OR "
            "(established_year >= 1900 AND established_year <= EXTRACT(YEAR FROM NOW()))",
            name="chk_established_year",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=func.uuid_generate_v4(),
    )

    dept_code: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
        comment="Short uppercase code, e.g. CS, EC, ME",
    )

    dept_name: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
    )

    hod_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    hod_email: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    hod_mobile: Mapped[Optional[str]] = mapped_column(String(15), nullable=True)

    established_year: Mapped[Optional[int]] = mapped_column(
        SmallInteger, nullable=True
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="true"
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    # ── Relationships ─────────────────────────────────────────────────────────
    courses: Mapped[List["Course"]] = relationship(
        "Course",
        back_populates="department",
        lazy="raise",
    )

    batches: Mapped[List["Batch"]] = relationship(
        "Batch",
        back_populates="department",
        lazy="raise",
    )

    # back_populates counterpart for Student.department
    students: Mapped[List["Student"]] = relationship(
        "Student",
        back_populates="department",
        foreign_keys="[Student.dept_id]",
        lazy="raise",
    )

    def __repr__(self) -> str:
        return f"<Department code={self.dept_code!r} name={self.dept_name!r}>"


# =============================================================================
# Course
# =============================================================================

class Course(Base):
    """ORM model for the ``courses`` table."""

    __tablename__ = "courses"

    __table_args__ = (
        UniqueConstraint("course_code", name="uq_course_code"),
        CheckConstraint("duration_years BETWEEN 1 AND 7",    name="chk_duration_years"),
        CheckConstraint("total_semesters BETWEEN 1 AND 14",  name="chk_total_semesters"),
        CheckConstraint("total_semesters = duration_years * 2", name="chk_sem_vs_years"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=func.uuid_generate_v4(),
    )

    dept_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("departments.id", ondelete="RESTRICT", name="fk_courses_dept"),
        nullable=False,
    )

    course_code: Mapped[str] = mapped_column(String(20), nullable=False)
    course_name: Mapped[str] = mapped_column(String(200), nullable=False)
    degree_type: Mapped[DegreeType] = mapped_column(_degree_type_pg, nullable=False)
    duration_years: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    total_semesters: Mapped[int] = mapped_column(SmallInteger, nullable=False)

    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="true"
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    # ── Relationships ─────────────────────────────────────────────────────────
    department: Mapped["Department"] = relationship(
        "Department",
        back_populates="courses",
        lazy="raise",
    )

    batches: Mapped[List["Batch"]] = relationship(
        "Batch",
        back_populates="course",
        lazy="raise",
    )

    def __repr__(self) -> str:
        return f"<Course code={self.course_code!r} name={self.course_name!r}>"


# =============================================================================
# Batch
# =============================================================================

class Batch(Base):
    """ORM model for the ``batches`` table."""

    __tablename__ = "batches"

    __table_args__ = (
        UniqueConstraint("batch_name", name="uq_batch_name"),
        CheckConstraint("passout_year > admission_year", name="chk_passout_after_admission"),
        CheckConstraint("admission_year >= 2000",        name="chk_admission_year"),
        CheckConstraint("max_intake BETWEEN 1 AND 500",  name="chk_max_intake"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=func.uuid_generate_v4(),
    )

    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("courses.id", ondelete="RESTRICT", name="fk_batches_course"),
        nullable=False,
    )

    dept_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("departments.id", ondelete="RESTRICT", name="fk_batches_dept"),
        nullable=False,
    )

    batch_name: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        comment='e.g. "CS-2021-25"',
    )

    admission_year: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    passout_year: Mapped[int] = mapped_column(SmallInteger, nullable=False)

    max_intake: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, server_default="60"
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="true"
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    # ── Relationships ─────────────────────────────────────────────────────────
    course: Mapped["Course"] = relationship(
        "Course",
        back_populates="batches",
        lazy="raise",
    )

    department: Mapped["Department"] = relationship(
        "Department",
        back_populates="batches",
        foreign_keys=[dept_id],
        lazy="raise",
    )

    semesters: Mapped[List["Semester"]] = relationship(
        "Semester",
        back_populates="batch",
        cascade="all, delete-orphan",
        lazy="raise",
        order_by="Semester.semester_number",
    )

    # back_populates counterpart for Student.batch
    students: Mapped[List["Student"]] = relationship(
        "Student",
        back_populates="batch",
        foreign_keys="[Student.batch_id]",
        lazy="raise",
    )

    def __repr__(self) -> str:
        return f"<Batch name={self.batch_name!r} year={self.admission_year}>"


# =============================================================================
# Semester
# =============================================================================

class Semester(Base):
    """ORM model for the ``semesters`` table."""

    __tablename__ = "semesters"

    __table_args__ = (
        UniqueConstraint("batch_id", "semester_number", name="uq_batch_semester"),
        CheckConstraint("semester_number BETWEEN 1 AND 14", name="chk_semester_number"),
        CheckConstraint(
            "end_date IS NULL OR start_date IS NULL OR end_date > start_date",
            name="chk_end_after_start",
        ),
        # Partial unique index (one current semester per batch) is defined in
        # schema.sql as a DDL index; listed here as a comment for Alembic awareness.
        # uq_one_current_per_batch: UNIQUE (batch_id) WHERE is_current = TRUE
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=func.uuid_generate_v4(),
    )

    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("batches.id", ondelete="RESTRICT", name="fk_semesters_batch"),
        nullable=False,
    )

    semester_number: Mapped[int] = mapped_column(SmallInteger, nullable=False)

    academic_year: Mapped[int] = mapped_column(
        SmallInteger,
        nullable=False,
        comment="e.g. 2024 means the 2024-25 academic year",
    )

    start_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    end_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    is_current: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )

    is_locked: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default="false",
        comment="Set True after results are processed; blocks attendance changes",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    # ── Relationships ─────────────────────────────────────────────────────────
    batch: Mapped["Batch"] = relationship(
        "Batch",
        back_populates="semesters",
        lazy="raise",
    )

    def __repr__(self) -> str:
        return (
            f"<Semester batch_id={self.batch_id!s:.8} "
            f"number={self.semester_number} "
            f"current={self.is_current}>"
        )