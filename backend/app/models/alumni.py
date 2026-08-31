"""
app/models/alumni.py
~~~~~~~~~~~~~~~~~~~~
ORM models for the Alumni & Passout Workflow module.

Tables
──────
  passout_records  →  created when a student completes their programme
  alumni            →  extended profile for graduated students
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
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
# PassoutRecord
# =============================================================================

class PassoutRecord(Base):
    """
    Created when a student completes their programme.
    Triggers alumni record creation and changes students.status to 'passout'.
    """

    __tablename__ = "passout_records"

    __table_args__ = (
        UniqueConstraint("student_id", name="uq_passout_student"),
        CheckConstraint(
            "final_cgpa IS NULL OR (final_cgpa >= 0 AND final_cgpa <= 10)",
            name="chk_final_cgpa",
        ),
        CheckConstraint("passout_year >= graduation_year", name="chk_passout_year"),
        Index("idx_passout_batch",     "batch_id"),
        Index("idx_passout_grad_year", "graduation_year"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True,
        default=uuid.uuid4, server_default=func.uuid_generate_v4(),
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("students.id", ondelete="RESTRICT", name="fk_passout_student"),
        nullable=False,
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("batches.id", ondelete="RESTRICT", name="fk_passout_batch"),
        nullable=False,
    )
    graduation_year: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    passout_year: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    final_cgpa: Mapped[Optional[Decimal]] = mapped_column(Numeric(4, 2), nullable=True)
    total_backlogs: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, server_default="0",
    )
    degree_cert_number: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    degree_cert_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    migration_cert_number: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    migration_cert_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    cert_generated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )
    processed_by: Mapped[str] = mapped_column(String(80), nullable=False)
    processed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(),
    )
    remarks: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Relationships
    student: Mapped["Student"] = relationship(
        "Student", back_populates="passout_record", lazy="raise",
    )
    alumni_profile: Mapped[Optional["Alumni"]] = relationship(
        "Alumni", back_populates="passout_record", lazy="raise",
        uselist=False,
    )

    def __repr__(self) -> str:
        return (
            f"<PassoutRecord student={self.student_id!s:.8} "
            f"year={self.passout_year} cgpa={self.final_cgpa}>"
        )


# =============================================================================
# Alumni
# =============================================================================

class Alumni(Base):
    """Extended profile for graduated students. 1:1 with students and passout_records."""

    __tablename__ = "alumni"

    __table_args__ = (
        UniqueConstraint("student_id",        name="uq_alumni_student"),
        UniqueConstraint("passout_record_id", name="uq_alumni_passout_record"),
        CheckConstraint(
            "package_lpa IS NULL OR package_lpa > 0",
            name="chk_package_positive",
        ),
        Index("idx_alumni_company", "company_name"),
        Index("idx_alumni_city",    "current_city"),
        Index("idx_alumni_status",  "employment_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True,
        default=uuid.uuid4, server_default=func.uuid_generate_v4(),
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("students.id", ondelete="RESTRICT", name="fk_alumni_student"),
        nullable=False,
    )
    passout_record_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("passout_records.id", ondelete="RESTRICT", name="fk_alumni_passout"),
        nullable=False,
    )

    # Employment
    employment_status: Mapped[Optional[str]] = mapped_column(
        String(30), nullable=True, server_default="unknown",
    )
    company_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    designation: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    package_lpa: Mapped[Optional[Decimal]] = mapped_column(Numeric(6, 2), nullable=True)
    company_city: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    company_country: Mapped[Optional[str]] = mapped_column(
        String(60), nullable=True, server_default="India",
    )
    joined_date: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )

    # Higher education
    higher_studies_inst: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    higher_studies_prog: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    higher_studies_country: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    higher_studies_year: Mapped[Optional[int]] = mapped_column(SmallInteger, nullable=True)

    # Current contact
    current_mobile: Mapped[Optional[str]] = mapped_column(String(15), nullable=True)
    current_email: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    current_city: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    current_state: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    linkedin_url: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)

    is_contactable: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="true",
    )
    opted_newsletter: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="true",
    )
    profile_updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False,
        server_default=func.now(), onupdate=func.now(),
    )

    # Relationships
    student: Mapped["Student"] = relationship(
        "Student", back_populates="alumni_profile", lazy="raise",
    )
    passout_record: Mapped["PassoutRecord"] = relationship(
        "PassoutRecord", back_populates="alumni_profile", lazy="raise",
    )

    def __repr__(self) -> str:
        return (
            f"<Alumni student={self.student_id!s:.8} "
            f"company={self.company_name!r}>"
        )