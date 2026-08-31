"""
app/models/fee.py
~~~~~~~~~~~~~~~~~
ORM models for the Fee Management module.

Tables
──────
  fee_categories   →  master list of fee types
  fee_structures   →  amount per category/course/semester
  fee_ledger       →  per-student obligation (one row per structure)
  fee_payments     →  individual payment transactions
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
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.student import Student
    from app.models.academic import Course, Semester


# =============================================================================
# Python Enum mirrors
# =============================================================================

class FeeStatus(str, enum.Enum):
    """Maps to PostgreSQL type ``fee_status``"""
    UNPAID  = "unpaid"
    PARTIAL = "partial"
    PAID    = "paid"
    OVERDUE = "overdue"
    WAIVED  = "waived"


class PaymentMode(str, enum.Enum):
    """Maps to PostgreSQL type ``payment_mode``"""
    CASH         = "cash"
    ONLINE       = "online"
    DEMAND_DRAFT = "demand_draft"
    CHEQUE       = "cheque"
    NEFT         = "neft"
    UPI          = "upi"


_fee_status_pg = Enum(
    FeeStatus, name="fee_status", create_type=False,
    values_callable=lambda obj: [e.value for e in obj],
)
_payment_mode_pg = Enum(
    PaymentMode, name="payment_mode", create_type=False,
    values_callable=lambda obj: [e.value for e in obj],
)


# =============================================================================
# FeeCategory
# =============================================================================

class FeeCategory(Base):
    """Master list of fee types: TUITION, EXAM, LIBRARY, HOSTEL, etc."""

    __tablename__ = "fee_categories"

    __table_args__ = (
        UniqueConstraint("code", name="uq_fee_cat_code"),
        UniqueConstraint("name", name="uq_fee_cat_name"),
        CheckConstraint("code = UPPER(code)", name="chk_fee_cat_code_upper"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True,
        default=uuid.uuid4, server_default=func.uuid_generate_v4(),
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    code: Mapped[str] = mapped_column(String(20),  nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_mandatory: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    display_order: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False,
        server_default=func.now(), onupdate=func.now(),
    )

    # Relationships
    fee_structures: Mapped[List["FeeStructure"]] = relationship(
        "FeeStructure", back_populates="fee_category", lazy="raise",
    )

    def __repr__(self) -> str:
        return f"<FeeCategory code={self.code!r} name={self.name!r}>"


# =============================================================================
# FeeStructure
# =============================================================================

class FeeStructure(Base):
    """Amount charged per fee category per course per semester."""

    __tablename__ = "fee_structures"

    __table_args__ = (
        UniqueConstraint(
            "fee_cat_id", "course_id", "semester_id", "academic_year",
            name="uq_fee_structure",
        ),
        CheckConstraint("amount > 0",        name="chk_amount_positive"),
        CheckConstraint("fine_per_day >= 0", name="chk_fine_gte_zero"),
        Index("idx_fee_structure_course",   "course_id"),
        Index("idx_fee_structure_semester", "semester_id"),
        Index("idx_fee_structure_year",     "academic_year"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True,
        default=uuid.uuid4, server_default=func.uuid_generate_v4(),
    )
    fee_cat_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("fee_categories.id", ondelete="RESTRICT", name="fk_fee_struct_cat"),
        nullable=False,
    )
    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("courses.id", ondelete="RESTRICT", name="fk_fee_struct_course"),
        nullable=False,
    )
    semester_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("semesters.id", ondelete="RESTRICT", name="fk_fee_struct_semester"),
        nullable=False,
    )
    academic_year: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    fine_per_day: Mapped[Decimal] = mapped_column(
        Numeric(8, 2), nullable=False, server_default="0.00"
    )
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    remarks: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False,
        server_default=func.now(), onupdate=func.now(),
    )

    # Relationships
    fee_category: Mapped["FeeCategory"] = relationship(
        "FeeCategory", back_populates="fee_structures", lazy="raise",
    )
    ledger_entries: Mapped[List["FeeLedger"]] = relationship(
        "FeeLedger", back_populates="fee_structure", lazy="raise",
    )

    def __repr__(self) -> str:
        return (
            f"<FeeStructure cat={self.fee_cat_id!s:.8} "
            f"amount={self.amount} year={self.academic_year}>"
        )


# =============================================================================
# FeeLedger
# =============================================================================

class FeeLedger(Base):
    """
    Per-student materialised fee obligation.
    One row per student per fee_structure.
    balance is a PostgreSQL GENERATED column: amount_due + fine - paid - waived.
    """

    __tablename__ = "fee_ledger"

    __table_args__ = (
        UniqueConstraint(
            "student_id", "fee_structure_id",
            name="uq_ledger_student_structure",
        ),
        CheckConstraint("amount_due > 0",    name="chk_amount_due_pos"),
        CheckConstraint("amount_paid >= 0",  name="chk_amount_paid_gte"),
        CheckConstraint("fine_amount >= 0",  name="chk_fine_gte"),
        CheckConstraint("waived_amount >= 0", name="chk_waived_gte"),
        CheckConstraint(
            "amount_paid <= amount_due + fine_amount",
            name="chk_paid_lte_due",
        ),
        Index("idx_fee_ledger_student",  "student_id"),
        Index("idx_fee_ledger_status",   "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True,
        default=uuid.uuid4, server_default=func.uuid_generate_v4(),
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("students.id", ondelete="RESTRICT", name="fk_ledger_student"),
        nullable=False,
    )
    fee_structure_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("fee_structures.id", ondelete="RESTRICT", name="fk_ledger_structure"),
        nullable=False,
    )
    amount_due: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    amount_paid: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), nullable=False, server_default="0.00"
    )
    fine_amount: Mapped[Decimal] = mapped_column(
        Numeric(8, 2), nullable=False, server_default="0.00"
    )
    waived_amount: Mapped[Decimal] = mapped_column(
        Numeric(8, 2), nullable=False, server_default="0.00"
    )
    # balance is a GENERATED column in PostgreSQL — read-only from ORM
    # We declare it without insert/update so SQLAlchemy never tries to write it
    status: Mapped[FeeStatus] = mapped_column(
        _fee_status_pg, nullable=False, server_default="unpaid"
    )
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    waiver_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    waived_by: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False,
        server_default=func.now(), onupdate=func.now(),
    )

    # Relationships
    student: Mapped["Student"] = relationship(
        "Student", back_populates="fee_ledger_entries", lazy="raise",
    )
    fee_structure: Mapped["FeeStructure"] = relationship(
        "FeeStructure", back_populates="ledger_entries", lazy="raise",
    )
    payments: Mapped[List["FeePayment"]] = relationship(
        "FeePayment", back_populates="ledger",
        cascade="all, delete-orphan", lazy="raise",
        order_by="FeePayment.paid_at.desc()",
    )

    # ── Computed balance (Python-side, mirrors the DB generated column) ───────
    @property
    def balance(self) -> Decimal:
        return self.amount_due + self.fine_amount - self.amount_paid - self.waived_amount

    def recalculate_status(self) -> None:
        """Update status based on current payment figures."""
        from datetime import date as _date
        bal = self.balance
        if bal <= 0:
            self.status = FeeStatus.PAID
        elif self.amount_paid > 0:
            self.status = FeeStatus.PARTIAL
        elif _date.today() > self.due_date:
            self.status = FeeStatus.OVERDUE
        else:
            self.status = FeeStatus.UNPAID

    def __repr__(self) -> str:
        return (
            f"<FeeLedger student={self.student_id!s:.8} "
            f"due={self.amount_due} paid={self.amount_paid} "
            f"status={self.status.value!r}>"
        )


# =============================================================================
# FeePayment
# =============================================================================

class FeePayment(Base):
    """Individual payment transaction against a ledger entry."""

    __tablename__ = "fee_payments"

    __table_args__ = (
        UniqueConstraint("receipt_number", name="uq_receipt_number"),
        CheckConstraint("amount > 0", name="chk_payment_amount"),
        CheckConstraint(
            "payment_mode != 'cheque' OR cheque_number IS NOT NULL",
            name="chk_cheque_number",
        ),
        CheckConstraint(
            "payment_mode != 'demand_draft' OR dd_number IS NOT NULL",
            name="chk_dd_number",
        ),
        Index("idx_fee_payments_ledger",  "ledger_id"),
        Index("idx_fee_payments_mode",    "payment_mode"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True,
        default=uuid.uuid4, server_default=func.uuid_generate_v4(),
    )
    ledger_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("fee_ledger.id", ondelete="RESTRICT", name="fk_payment_ledger"),
        nullable=False,
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    payment_mode: Mapped[PaymentMode] = mapped_column(_payment_mode_pg, nullable=False)
    transaction_ref: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    receipt_number: Mapped[str] = mapped_column(String(40), nullable=False)
    bank_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    cheque_number: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    dd_number: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    paid_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    recorded_by: Mapped[str] = mapped_column(String(80), nullable=False)
    is_reversed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
    reversal_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reversed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    reversed_by: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    receipt_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    # Relationship
    ledger: Mapped["FeeLedger"] = relationship(
        "FeeLedger", back_populates="payments", lazy="raise",
    )

    def __repr__(self) -> str:
        return (
            f"<FeePayment receipt={self.receipt_number!r} "
            f"amount={self.amount} mode={self.payment_mode.value!r}>"
        )