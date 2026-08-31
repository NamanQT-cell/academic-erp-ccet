"""
app/schemas/alumni.py
~~~~~~~~~~~~~~~~~~~~~
Pydantic v2 schemas for the Alumni & Passout Workflow module.
"""

from __future__ import annotations

import re
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator


# =============================================================================
# Passout Processing
# =============================================================================

class PassoutEligibilityCheck(BaseModel):
    """Returned by the eligibility check before passout is allowed."""
    student_id: uuid.UUID
    is_eligible: bool
    blocking_reasons: List[str] = []
    pending_fee_balance: Decimal = Decimal("0.00")
    current_status: str
    semesters_completed: int
    semesters_required: int


class PassoutProcessRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    student_id: uuid.UUID       = Field(..., description="Student to process for passout")
    graduation_year: int        = Field(..., ge=2000, le=2100, examples=[2024])
    passout_year: int           = Field(..., ge=2000, le=2100, examples=[2024])
    final_cgpa: Optional[Decimal] = Field(default=None, ge=0, le=10, examples=[8.75])
    total_backlogs: int          = Field(default=0, ge=0)
    processed_by: str            = Field(..., min_length=2, max_length=80)
    generate_certificates: bool  = Field(default=True)
    remarks: Optional[str]       = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def passout_after_graduation(self) -> "PassoutProcessRequest":
        if self.passout_year < self.graduation_year:
            raise ValueError("passout_year cannot be before graduation_year")
        return self


class PassoutRecordResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    student_id: uuid.UUID
    batch_id: uuid.UUID
    graduation_year: int
    passout_year: int
    final_cgpa: Optional[Decimal]
    total_backlogs: int
    degree_cert_number: Optional[str]
    degree_cert_path: Optional[str]
    migration_cert_number: Optional[str]
    migration_cert_path: Optional[str]
    cert_generated_at: Optional[datetime]
    processed_by: str
    processed_at: datetime
    remarks: Optional[str]


class BatchPassoutRequest(BaseModel):
    """Process passout for all eligible students in a batch."""
    model_config = ConfigDict(str_strip_whitespace=True)

    batch_id: uuid.UUID         = Field(..., description="FK → batches.id")
    graduation_year: int        = Field(..., ge=2000, le=2100)
    passout_year: int           = Field(..., ge=2000, le=2100)
    processed_by: str           = Field(..., min_length=2, max_length=80)
    generate_certificates: bool = Field(default=True)
    skip_ineligible: bool       = Field(
        default=True,
        description="If True, skip students who fail eligibility instead of failing the whole batch",
    )


class BatchPassoutResult(BaseModel):
    batch_id: uuid.UUID
    total_students: int
    processed: int
    skipped: int
    skipped_details: List[dict] = []


# =============================================================================
# Alumni Profile
# =============================================================================

class AlumniUpdate(BaseModel):
    """Update an alumni's employment/contact info."""
    model_config = ConfigDict(str_strip_whitespace=True)

    employment_status: Optional[str] = Field(
        default=None,
        examples=["employed"],
        description="employed | higher_studies | self_employed | unemployed | unknown",
    )
    company_name: Optional[str] = Field(default=None, max_length=200)
    designation: Optional[str]  = Field(default=None, max_length=150)
    package_lpa: Optional[Decimal] = Field(default=None, gt=0, examples=[6.5])
    company_city: Optional[str] = Field(default=None, max_length=80)
    company_country: Optional[str] = Field(default=None, max_length=60)
    joined_date: Optional[date] = None

    higher_studies_inst: Optional[str] = Field(default=None, max_length=200)
    higher_studies_prog: Optional[str] = Field(default=None, max_length=150)
    higher_studies_country: Optional[str] = Field(default=None, max_length=60)
    higher_studies_year: Optional[int] = Field(default=None, ge=2000, le=2100)

    current_mobile: Optional[str] = None
    current_email: Optional[EmailStr] = None
    current_city: Optional[str]  = Field(default=None, max_length=80)
    current_state: Optional[str] = Field(default=None, max_length=60)
    linkedin_url: Optional[str]  = Field(default=None, max_length=300)

    is_contactable: Optional[bool] = None
    opted_newsletter: Optional[bool] = None

    @field_validator("current_mobile")
    @classmethod
    def validate_mobile(cls, v):
        if v is None:
            return v
        v = v.strip()
        if not re.fullmatch(r"[6-9][0-9]{9}", v):
            raise ValueError("Must be a 10-digit Indian mobile number starting with 6-9")
        return v

    @field_validator("employment_status")
    @classmethod
    def validate_employment_status(cls, v):
        if v is None:
            return v
        allowed = {"employed", "higher_studies", "self_employed", "unemployed", "unknown"}
        if v not in allowed:
            raise ValueError(f"employment_status must be one of: {', '.join(allowed)}")
        return v

    @model_validator(mode="after")
    def at_least_one_field(self):
        if all(getattr(self, f) is None for f in self.model_fields):
            raise ValueError("Update payload must contain at least one field")
        return self


class AlumniResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    student_id: uuid.UUID
    passout_record_id: uuid.UUID
    employment_status: Optional[str]
    company_name: Optional[str]
    designation: Optional[str]
    package_lpa: Optional[Decimal]
    company_city: Optional[str]
    company_country: Optional[str]
    joined_date: Optional[datetime]
    higher_studies_inst: Optional[str]
    higher_studies_prog: Optional[str]
    higher_studies_country: Optional[str]
    higher_studies_year: Optional[int]
    current_mobile: Optional[str]
    current_email: Optional[str]
    current_city: Optional[str]
    current_state: Optional[str]
    linkedin_url: Optional[str]
    is_contactable: bool
    opted_newsletter: bool
    profile_updated_at: datetime
    created_at: datetime


class AlumniDirectoryEntry(BaseModel):
    """Lightweight projection for the alumni directory listing."""
    id: uuid.UUID
    student_id: uuid.UUID
    full_name: str
    admission_number: str
    dept_name: str
    course_name: str
    batch_name: str
    passout_year: int
    employment_status: Optional[str]
    company_name: Optional[str]
    designation: Optional[str]
    current_city: Optional[str]
    is_contactable: bool


class AlumniSearchParams(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    search: Optional[str] = Field(default=None, min_length=2, max_length=100)
    dept_id: Optional[uuid.UUID] = None
    course_id: Optional[uuid.UUID] = None
    passout_year: Optional[int] = Field(default=None, ge=2000)
    employment_status: Optional[str] = None
    company_name: Optional[str] = None
    current_city: Optional[str] = None

    page: int  = Field(default=1, ge=1, le=10000)
    limit: int = Field(default=20, ge=1, le=200)

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.limit


# =============================================================================
# Alumni statistics (for dashboard)
# =============================================================================

class AlumniStatsResponse(BaseModel):
    total_alumni: int
    employed_count: int
    higher_studies_count: int
    self_employed_count: int
    unemployed_count: int
    unknown_count: int
    avg_package_lpa: Optional[float]
    top_companies: List[dict]
    by_passout_year: List[dict]