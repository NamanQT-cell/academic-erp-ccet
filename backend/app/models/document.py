"""
app/models/document.py
~~~~~~~~~~~~~~~~~~~~~~
ORM model for the ``student_documents`` table.

One row per document type per student.  Enforced by the
``uq_student_doc_type`` unique constraint on (student_id, doc_type).

File content is NEVER stored in the database — only the storage path.
"""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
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
# Python enum mirror
# =============================================================================

class DocumentType(str, enum.Enum):
    """Maps to PostgreSQL type ``document_type``"""
    AADHAAR               = "aadhaar"
    TENTH_MARKSHEET       = "tenth_marksheet"
    TWELFTH_MARKSHEET     = "twelfth_marksheet"
    MIGRATION_CERTIFICATE = "migration_certificate"
    CHARACTER_CERTIFICATE = "character_certificate"
    PHOTOGRAPH            = "photograph"
    OTHER                 = "other"


_document_type_pg = Enum(
    DocumentType,
    name="document_type",
    create_type=False,   # already created by schema.sql
    values_callable=lambda obj: [e.value for e in obj],
)


# =============================================================================
# StudentDocument
# =============================================================================

class StudentDocument(Base):
    """ORM model for the ``student_documents`` table."""

    __tablename__ = "student_documents"

    __table_args__ = (
        UniqueConstraint(
            "student_id", "doc_type",
            name="uq_student_doc_type",
        ),
        Index("idx_student_docs_student", "student_id"),
        Index("idx_student_docs_type",    "doc_type"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=func.uuid_generate_v4(),
    )

    student_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "students.id",
            ondelete="CASCADE",
            name="fk_student_docs_student",
        ),
        nullable=False,
    )

    doc_type: Mapped[DocumentType] = mapped_column(
        _document_type_pg,
        nullable=False,
    )

    file_path: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
        comment="Relative path in object storage (S3 key or local path)",
    )

    original_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="Original filename as uploaded by the user",
    )

    file_size_kb: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    mime_type: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)

    is_verified: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )

    verified_by: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)

    verified_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # ── Relationship ──────────────────────────────────────────────────────────
    # back_populates counterpart for Student.documents
    student: Mapped["Student"] = relationship(
        "Student",
        back_populates="documents",
        lazy="raise",
    )

    def __repr__(self) -> str:
        return (
            f"<StudentDocument student_id={self.student_id!s:.8} "
            f"type={self.doc_type.value!r} "
            f"verified={self.is_verified}>"
        )
