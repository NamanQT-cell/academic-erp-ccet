"""
app/schemas/fee.py
~~~~~~~~~~~~~~~~~~
Pydantic v2 schemas for the Fee Management module.

Schemas
───────
  FeeCategoryCreate / FeeCategoryResponse
  FeeStructureCreate / FeeStructureResponse
  FeeLedgerResponse
  FeePaymentCreate / FeePaymentResponse
  FeeReceiptResponse
  DuesSummaryResponse
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.fee import FeeStatus, PaymentMode


# =============================================================================
# Fee Category
# =============================================================================

class FeeCategoryCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, use_enum_values=True)

    name: str = Field(..., min_length=2, max_length=100, examples=["Tuition Fee"])
    code: str = Field(..., min_length=2, max_length=20,  examples=["TUITION"])
    description: Optional[str] = Field(default=None, max_length=500)
    is_mandatory: bool = Field(default=True)
    display_order: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def uppercase_code(self) -> "FeeCategoryCreate":
        self.code = self.code.upper().strip()
        return self


class FeeCategoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, use_enum_values=True)

    id: uuid.UUID
    name: str
    code: str
    description: Optional[str]
    is_mandatory: bool
    is_active: bool
    display_order: int
    created_at: datetime


# =============================================================================
# Fee Structure
# =============================================================================

class FeeStructureCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, use_enum_values=True)

    fee_cat_id: uuid.UUID = Field(..., description="FK → fee_categories.id")
    course_id: uuid.UUID  = Field(..., description="FK → courses.id")
    semester_id: uuid.UUID = Field(..., description="FK → semesters.id")
    academic_year: int    = Field(..., ge=2000, le=2100, examples=[2024])
    amount: Decimal       = Field(..., gt=0, examples=[45000.00])
    fine_per_day: Decimal = Field(default=Decimal("0.00"), ge=0, examples=[50.00])
    due_date: date        = Field(..., examples=["2024-09-15"])
    remarks: Optional[str] = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def due_date_not_past(self) -> "FeeStructureCreate":
        if self.due_date < date.today():
            # Allow past due dates for historical data entry — just warn via field
            pass
        return self


class FeeStructureResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, use_enum_values=True)

    id: uuid.UUID
    fee_cat_id: uuid.UUID
    course_id: uuid.UUID
    semester_id: uuid.UUID
    academic_year: int
    amount: Decimal
    fine_per_day: Decimal
    due_date: date
    is_active: bool
    remarks: Optional[str]
    created_by: Optional[str]
    created_at: datetime


# =============================================================================
# Fee Ledger
# =============================================================================

class FeeLedgerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, use_enum_values=True)

    id: uuid.UUID
    student_id: uuid.UUID
    fee_structure_id: uuid.UUID
    amount_due: Decimal
    amount_paid: Decimal
    fine_amount: Decimal
    waived_amount: Decimal
    balance: Decimal
    status: FeeStatus
    due_date: date
    waiver_reason: Optional[str]
    waived_by: Optional[str]
    created_at: datetime
    updated_at: datetime

    # Payments nested inside ledger response
    payments: List["FeePaymentResponse"] = []


class WaiverRequest(BaseModel):
    """Apply a fee waiver to a ledger entry."""
    waived_amount: Decimal = Field(..., gt=0, examples=[5000.00])
    waiver_reason: str     = Field(..., min_length=5, max_length=500)
    waived_by: str         = Field(..., min_length=2, max_length=80)


# =============================================================================
# Fee Payment
# =============================================================================

class FeePaymentCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, use_enum_values=True)

    ledger_id: uuid.UUID     = Field(..., description="FK → fee_ledger.id")
    amount: Decimal          = Field(..., gt=0, examples=[15000.00])
    payment_mode: PaymentMode = Field(..., examples=[PaymentMode.ONLINE])
    transaction_ref: Optional[str] = Field(default=None, max_length=100)
    bank_name: Optional[str]       = Field(default=None, max_length=100)
    cheque_number: Optional[str]   = Field(default=None, max_length=30)
    dd_number: Optional[str]       = Field(default=None, max_length=30)
    paid_at: Optional[datetime]    = Field(default=None)
    recorded_by: str               = Field(..., min_length=2, max_length=80)

    @model_validator(mode="after")
    def validate_payment_mode_fields(self) -> "FeePaymentCreate":
        if self.payment_mode == PaymentMode.CHEQUE and not self.cheque_number:
            raise ValueError("cheque_number is required when payment_mode is 'cheque'")
        if self.payment_mode == PaymentMode.DEMAND_DRAFT and not self.dd_number:
            raise ValueError("dd_number is required when payment_mode is 'demand_draft'")
        if self.payment_mode in (PaymentMode.ONLINE, PaymentMode.NEFT, PaymentMode.UPI):
            if not self.transaction_ref:
                raise ValueError(
                    f"transaction_ref is required for {self.payment_mode} payments"
                )
        return self


class FeePaymentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, use_enum_values=True)

    id: uuid.UUID
    ledger_id: uuid.UUID
    amount: Decimal
    payment_mode: PaymentMode
    transaction_ref: Optional[str]
    receipt_number: str
    bank_name: Optional[str]
    cheque_number: Optional[str]
    dd_number: Optional[str]
    paid_at: datetime
    recorded_by: str
    is_reversed: bool
    reversal_reason: Optional[str]
    receipt_path: Optional[str]
    created_at: datetime


class ReversalRequest(BaseModel):
    """Reverse / void a payment."""
    reversal_reason: str = Field(..., min_length=5, max_length=500)
    reversed_by: str     = Field(..., min_length=2, max_length=80)


# =============================================================================
# Dues Summary (for reports)
# =============================================================================

class DuesSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    student_id: uuid.UUID
    admission_number: str
    full_name: str
    dept_name: str
    batch_name: str
    total_due: Decimal
    total_paid: Decimal
    total_fine: Decimal
    total_balance: Decimal
    pending_items: int


# =============================================================================
# Bulk ledger generation request
# =============================================================================

class BulkLedgerGenerateRequest(BaseModel):
    """
    Generate fee ledger entries for all students in a batch+semester
    based on existing fee structures for their course.
    """
    semester_id: uuid.UUID = Field(..., description="FK → semesters.id")
    batch_id: uuid.UUID    = Field(..., description="FK → batches.id")
    academic_year: int     = Field(..., ge=2000, examples=[2024])
    created_by: str        = Field(..., min_length=2, max_length=80)


# Update forward reference
FeeLedgerResponse.model_rebuild()