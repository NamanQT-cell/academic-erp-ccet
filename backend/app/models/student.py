"""
app/models/student.py
~~~~~~~~~~~~~~~~~~~~~
SQLAlchemy 2.0 async ORM model for the `students` table.

Design notes
────────────
- Uses the SQLAlchemy 2.0 ``Mapped`` / ``mapped_column`` declarative style
  throughout.  No legacy ``Column()`` calls.
- PostgreSQL ENUM types are declared with ``create_type=False`` because the
  types already exist in the database (created by schema.sql).  SQLAlchemy
  will NOT attempt to CREATE TYPE again; it only references the existing
  pg type by name.
- All constraints, indexes, and check expressions mirror schema.sql exactly
  so that Alembic ``--autogenerate`` produces a clean diff.
- ``first_name`` / ``last_name`` are surfaced as Python ``hybrid_property``
  attributes that read from / write to the single ``full_name`` column that
  the database stores.  This satisfies the requirement while keeping a single
  canonical column.
- Relationships use ``lazy="raise"`` (the 2.0 default for async) so any
  accidental synchronous access raises an error immediately rather than
  silently issuing a blocking query.
"""

from __future__ import annotations

import enum
import re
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
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

# Guard forward references: import related models only during type-checking
# to avoid circular imports at runtime.
if TYPE_CHECKING:
    from app.models.academic import Batch, Department, Semester
    from app.models.document import StudentDocument


# =============================================================================
# Python Enum mirrors — kept in sync with the PostgreSQL ENUM types in
# schema.sql so Pydantic schemas and service code can import from one place.
# =============================================================================

class StudentStatus(str, enum.Enum):
    """
    Maps to PostgreSQL type  ``student_status``

    Transitions
    ───────────
    active → suspended | detained | passout | cancelled
    suspended → active | cancelled
    detained  → active
    passout   → alumni  (set by the Alumni workflow)
    """
    ACTIVE     = "active"
    SUSPENDED  = "suspended"
    DETAINED   = "detained"
    PASSOUT    = "passout"
    ALUMNI     = "alumni"
    CANCELLED  = "cancelled"


class GenderType(str, enum.Enum):
    """Maps to PostgreSQL type  ``gender_type``"""
    MALE   = "male"
    FEMALE = "female"
    OTHER  = "other"


class CategoryType(str, enum.Enum):
    """
    Maps to PostgreSQL type  ``category_type``
    Indian reservation categories used for seat allocation.
    """
    GENERAL = "general"
    OBC     = "obc"
    SC      = "sc"
    ST      = "st"
    EWS     = "ews"
    OTHER   = "other"


class BloodGroupType(str, enum.Enum):
    """Maps to PostgreSQL type  ``blood_group_type``"""
    A_POS  = "A+"
    A_NEG  = "A-"
    B_POS  = "B+"
    B_NEG  = "B-"
    AB_POS = "AB+"
    AB_NEG = "AB-"
    O_POS  = "O+"
    O_NEG  = "O-"
    UNKNOWN = "unknown"


# =============================================================================
# SQLAlchemy Enum type objects
# Each is bound to the PostgreSQL type already created by schema.sql.
# ``create_type=False``  — do NOT issue CREATE TYPE on metadata.create_all()
# ``schema=None``        — types live in the public schema
# ``name``               — must match the pg type name exactly
# =============================================================================

_student_status_pg = Enum(
    StudentStatus,
    name="student_status",
    create_type=False,    # type exists in DB from schema.sql
    values_callable=lambda obj: [e.value for e in obj],
)

_gender_type_pg = Enum(
    GenderType,
    name="gender_type",
    create_type=False,
    values_callable=lambda obj: [e.value for e in obj],
)

_category_type_pg = Enum(
    CategoryType,
    name="category_type",
    create_type=False,
    values_callable=lambda obj: [e.value for e in obj],
)

_blood_group_type_pg = Enum(
    BloodGroupType,
    name="blood_group_type",
    create_type=False,
    values_callable=lambda obj: [e.value for e in obj],
)


# =============================================================================
# Student model
# =============================================================================

class Student(Base):
    """
    ORM model for the ``students`` table.

    Column groups
    ─────────────
    Identifiers   : id, admission_number, roll_number, reg_number
    Personal      : full_name (→ first_name/last_name hybrid), father_name,
                    mother_name, dob, gender, category, blood_group
    Contact       : mobile, email, alt_mobile
    Address       : address, state, district, pincode
    Academic      : dept_id, course_id, batch_id, current_sem_id,
                    admission_year
    Status/Media  : status, photo_path, is_deleted
    Audit         : created_by, created_at, updated_at

    Hybrid properties
    ─────────────────
    first_name  : Returns the portion of full_name before the first space.
                  Setter updates full_name by joining with the stored last name.
    last_name   : Returns everything after the first space in full_name.
                  Setter updates full_name by joining with the stored first name.

    Relationships (lazy="raise" — must be explicitly loaded in async context)
    ─────────────────────────────────────────────────────────────────────────
    department    : Many-to-one → Department
    batch         : Many-to-one → Batch
    current_sem   : Many-to-one → Semester  (nullable)
    documents     : One-to-many → StudentDocument
    """

    __tablename__ = "students"

    # Alembic autogenerate reads __table_args__ for constraints and indexes.
    __table_args__ = (
        # ── Unique constraints ────────────────────────────────────────────────
        UniqueConstraint("admission_number", name="uq_admission_number"),
        UniqueConstraint("roll_number",      name="uq_roll_number"),
        UniqueConstraint("email",            name="uq_student_email"),

        # ── Check constraints (mirror schema.sql exactly) ─────────────────────
        CheckConstraint(
            r"mobile ~ '^[6-9][0-9]{9}$'",
            name="chk_mobile",
        ),
        CheckConstraint(
            r"pincode ~ '^[1-9][0-9]{5}$'",
            name="chk_pincode",
        ),
        CheckConstraint(
            "dob <= CURRENT_DATE - INTERVAL '14 years'",
            name="chk_dob",
        ),
        CheckConstraint(
            "admission_year >= 2000",
            name="chk_admission_year",
        ),

        # ── Indexes ───────────────────────────────────────────────────────────
        # Trigram index for ILIKE name search — uses pg_trgm extension.
        # GIN indexes cannot be created with sqlalchemy Index() directly
        # in a cross-database-safe way; they are maintained by schema.sql
        # and Alembic env.py (include_object filter).  Declared here only
        # as a comment so readers know they exist in the DB.
        #
        # idx_students_name_trgm  ON students USING GIN (full_name gin_trgm_ops)
        #
        # Standard B-tree partial indexes (is_deleted = FALSE predicate):
        Index(
            "idx_students_dept",
            "dept_id",
            postgresql_where="is_deleted = FALSE",
        ),
        Index(
            "idx_students_batch",
            "batch_id",
            postgresql_where="is_deleted = FALSE",
        ),
        Index(
            "idx_students_status",
            "status",
            postgresql_where="is_deleted = FALSE",
        ),
        Index("idx_students_mobile",    "mobile"),
        Index("idx_students_adm_year",  "admission_year"),
        # Functional index on lowercase email — declared in schema.sql;
        # not repeatable here without a raw DDL event listener, so omitted.
        # idx_students_email_lower  ON students (LOWER(email))
    )

    # ─────────────────────────────────────────────────────────────────────────
    # Columns
    # ─────────────────────────────────────────────────────────────────────────

    # ── Primary key ───────────────────────────────────────────────────────────
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=func.uuid_generate_v4(),
        comment="Surrogate primary key; UUID v4 generated by Python or PostgreSQL",
    )

    # ── Generated identifiers ─────────────────────────────────────────────────
    admission_number: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        index=False,                   # covered by uq_admission_number
        comment="Format: ADM-{YEAR}-{DEPT}-{SEQ}  e.g. ADM-2024-CS-001",
    )

    roll_number: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        comment="Format: {DEPT_CODE}{2-digit-year}{3-digit-seq}  e.g. CS24001",
    )

    reg_number: Mapped[Optional[str]] = mapped_column(
        String(40),
        nullable=True,
        comment="University registration number — assigned after university enrolment",
    )

    # ── Personal details ──────────────────────────────────────────────────────
    full_name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
        comment=(
            "Student's complete legal name as on documents. "
            "Use the first_name / last_name hybrid properties for split access."
        ),
    )

    father_name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    mother_name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    # ``date_of_birth`` — alias for the column (satisfies requirement naming)
    dob: Mapped[date] = mapped_column(
        Date,
        nullable=False,
        comment="Date of birth; student must be at least 14 years old (chk_dob)",
    )

    gender: Mapped[GenderType] = mapped_column(
        _gender_type_pg,
        nullable=False,
    )

    category: Mapped[CategoryType] = mapped_column(
        _category_type_pg,
        nullable=False,
        server_default="general",
    )

    blood_group: Mapped[BloodGroupType] = mapped_column(
        _blood_group_type_pg,
        nullable=False,
        server_default="unknown",
    )

    # ── Contact ───────────────────────────────────────────────────────────────
    # ``phone`` maps to ``mobile`` in the DB (satisfies requirement naming)
    mobile: Mapped[str] = mapped_column(
        String(15),
        nullable=False,
        comment="10-digit Indian mobile number; validated by chk_mobile regex",
    )

    email: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
        comment="Must be unique across all students; stored in original case",
    )

    alt_mobile: Mapped[Optional[str]] = mapped_column(
        String(15),
        nullable=True,
    )

    # ── Address ───────────────────────────────────────────────────────────────
    # ``address`` satisfies requirement; state/district/pincode are stored
    # separately for structured querying and reporting.
    address: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        comment="House / street / locality portion of the permanent address",
    )

    state: Mapped[str] = mapped_column(
        String(60),
        nullable=False,
    )

    district: Mapped[str] = mapped_column(
        String(60),
        nullable=False,
    )

    pincode: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
        comment="6-digit Indian postal code; validated by chk_pincode regex",
    )

    # ── Academic placement ────────────────────────────────────────────────────
    dept_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("departments.id", ondelete="RESTRICT", name="fk_students_dept"),
        nullable=False,
        comment="FK → departments.id",
    )

    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("courses.id", ondelete="RESTRICT", name="fk_students_course"),
        nullable=False,
        comment="FK → courses.id",
    )

    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("batches.id", ondelete="RESTRICT", name="fk_students_batch"),
        nullable=False,
        comment="FK → batches.id — the admission cohort",
    )

    current_sem_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "semesters.id",
            ondelete="SET NULL",
            name="fk_students_current_sem",
        ),
        nullable=True,
        comment="FK → semesters.id — updated each semester by the admin workflow",
    )

    admission_year: Mapped[int] = mapped_column(
        SmallInteger,
        nullable=False,
        comment="4-digit year of admission; must be ≥ 2000 (chk_admission_year)",
    )

    # ── Status and media ──────────────────────────────────────────────────────
    status: Mapped[StudentStatus] = mapped_column(
        _student_status_pg,
        nullable=False,
        server_default="active",
        comment="Student lifecycle status; drives access control and workflow gates",
    )

    photo_path: Mapped[Optional[str]] = mapped_column(
        String(500),
        nullable=True,
        comment="Relative path to profile photograph in object storage",
    )

    is_deleted: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default="false",
        comment="Soft-delete flag; use WHERE is_deleted = FALSE in all queries",
    )

    # ── Audit ─────────────────────────────────────────────────────────────────
    created_by: Mapped[Optional[str]] = mapped_column(
        String(80),
        nullable=True,
        comment="Username or staff ID of the admin who created the record",
    )

    # ``created_at`` satisfies requirement; stored as TIMESTAMPTZ
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        comment="Row creation timestamp; set once by the database server",
    )

    # ``updated_at`` satisfies requirement; maintained by set_updated_at trigger
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),           # SQLAlchemy-side update for when the
                                       # trigger isn't in scope (e.g. unit tests)
        comment="Last modification timestamp; maintained by DB trigger set_updated_at",
    )

    # ─────────────────────────────────────────────────────────────────────────
    # Hybrid properties — first_name / last_name splitting
    # ─────────────────────────────────────────────────────────────────────────

    @hybrid_property
    def first_name(self) -> str:
        """
        Return the first word of ``full_name``.

        Example: "Arjun Mehta" → "Arjun"
                 "Mary Ann Jones" → "Mary"
        """
        return self.full_name.split(" ", 1)[0] if self.full_name else ""

    @first_name.setter  # type: ignore[no-redef]
    def first_name(self, value: str) -> None:
        """
        Replace the first word of ``full_name`` with ``value``.
        Preserves the existing last-name portion.

        Example: student.first_name = "Raj"
                 full_name "Arjun Mehta" → "Raj Mehta"
        """
        parts = self.full_name.split(" ", 1) if self.full_name else ["", ""]
        last  = parts[1] if len(parts) > 1 else ""
        self.full_name = f"{value.strip()} {last}".strip()

    @hybrid_property
    def last_name(self) -> str:
        """
        Return everything after the first space in ``full_name``.

        Example: "Arjun Mehta"      → "Mehta"
                 "Mary Ann Jones"    → "Ann Jones"
                 "Cher"             → ""  (no space → empty string)
        """
        parts = self.full_name.split(" ", 1) if self.full_name else []
        return parts[1] if len(parts) > 1 else ""

    @last_name.setter  # type: ignore[no-redef]
    def last_name(self, value: str) -> None:
        """
        Replace the surname portion of ``full_name`` with ``value``.

        Example: student.last_name = "Kumar"
                 full_name "Arjun Mehta" → "Arjun Kumar"
        """
        first = self.first_name
        self.full_name = f"{first} {value.strip()}".strip()

    @hybrid_property
    def date_of_birth(self) -> date:
        """
        Alias for ``dob``.
        Exposes the requirement-specified name ``date_of_birth`` as a
        Python attribute that reads and writes the ``dob`` column.
        """
        return self.dob

    @date_of_birth.setter  # type: ignore[no-redef]
    def date_of_birth(self, value: date) -> None:
        self.dob = value

    @hybrid_property
    def phone(self) -> str:
        """
        Alias for ``mobile``.
        Exposes the requirement-specified name ``phone`` as a Python
        attribute backed by the ``mobile`` column.
        """
        return self.mobile

    @phone.setter  # type: ignore[no-redef]
    def phone(self, value: str) -> None:
        self.mobile = value

    # ─────────────────────────────────────────────────────────────────────────
    # Relationships
    # All use lazy="raise" so accidental sync access in async routes is
    # caught immediately as a programming error, not a silent N+1 query.
    # Eager-load via selectinload() / joinedload() in service methods.
    # ─────────────────────────────────────────────────────────────────────────

    department: Mapped["Department"] = relationship(
        "Department",
        foreign_keys=[dept_id],
        back_populates="students",
        lazy="raise",
        viewonly=False,
    )

    batch: Mapped["Batch"] = relationship(
        "Batch",
        foreign_keys=[batch_id],
        back_populates="students",
        lazy="raise",
    )

    current_sem: Mapped[Optional["Semester"]] = relationship(
        "Semester",
        foreign_keys=[current_sem_id],
        lazy="raise",
    )

    documents: Mapped[List["StudentDocument"]] = relationship(
        "StudentDocument",
        back_populates="student",
        cascade="all, delete-orphan",  # delete docs when student is hard-deleted
        lazy="raise",
        order_by="StudentDocument.uploaded_at.desc()",
    )

    fee_ledger_entries: Mapped[List["FeeLedger"]] = relationship(
        "FeeLedger",
        back_populates="student",
        lazy="raise",
    )

    attendance_records: Mapped[List["AttendanceRecord"]] = relationship(
        "AttendanceRecord",
        back_populates="student",
        lazy="raise",
        foreign_keys="[AttendanceRecord.student_id]",
    )
    passout_record: Mapped[Optional["PassoutRecord"]] = relationship(
        "PassoutRecord",
        back_populates="student",
        lazy="raise",
        uselist=False,
    )

    alumni_profile: Mapped[Optional["Alumni"]] = relationship(
        "Alumni",
        back_populates="student",
        lazy="raise",
    uselist=False,
    )

    # ─────────────────────────────────────────────────────────────────────────
    # Dunder methods
    # ─────────────────────────────────────────────────────────────────────────

    def __repr__(self) -> str:
        return (
            f"<Student id={self.id!s:.8} "
            f"admission={self.admission_number!r} "
            f"name={self.full_name!r} "
            f"status={self.status.value!r}>"
        )

    def __str__(self) -> str:
        return f"{self.full_name} ({self.admission_number})"

    # ─────────────────────────────────────────────────────────────────────────
    # Helper methods (pure Python, no DB calls)
    # ─────────────────────────────────────────────────────────────────────────

    def is_active(self) -> bool:
        """Return True only when the student's status is ACTIVE."""
        return self.status == StudentStatus.ACTIVE

    def can_pay_fees(self) -> bool:
        """
        Fee payments are only accepted for active or detained students.
        Suspended, passout, alumni, and cancelled students cannot pay.
        """
        return self.status in (StudentStatus.ACTIVE, StudentStatus.DETAINED)

    def soft_delete(self) -> None:
        """Mark the record as deleted without removing the database row."""
        self.is_deleted = True

    @staticmethod
    def _validate_mobile(mobile: str) -> bool:
        """
        Python-side validation mirror of the ``chk_mobile`` DB constraint.
        Call from the Pydantic schema validator so errors surface at the
        request layer before hitting the database.
        """
        return bool(re.match(r"^[6-9][0-9]{9}$", mobile))

    @staticmethod
    def _validate_pincode(pincode: str) -> bool:
        """
        Python-side validation mirror of the ``chk_pincode`` DB constraint.
        """
        return bool(re.match(r"^[1-9][0-9]{5}$", pincode))