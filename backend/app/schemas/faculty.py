"""
app/schemas/faculty.py
~~~~~~~~~~~~~~~~~~~~~~
Pydantic v2 schemas for the Faculty & Course Management module.
"""

from __future__ import annotations

import re
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.models.faculty import FacultyDesignation, SubjectType


# =============================================================================
# Faculty
# =============================================================================

class FacultyCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, use_enum_values=True)

    dept_id: uuid.UUID = Field(..., description="FK → departments.id")
    faculty_code: str  = Field(..., min_length=3, max_length=20, examples=["FAC-CSE-01"])
    full_name: str     = Field(..., min_length=2, max_length=150, examples=["Dr. Neha Joshi"])
    designation: FacultyDesignation = Field(
        default=FacultyDesignation.ASSISTANT_PROFESSOR,
        examples=[FacultyDesignation.ASSOCIATE_PROFESSOR],
    )
    specialisation: Optional[str] = Field(default=None, max_length=200)
    email: EmailStr = Field(..., examples=["neha.joshi@college.edu"])
    mobile: Optional[str] = Field(default=None, examples=["9876600001"])
    joining_date: Optional[date] = Field(default=None)
    max_weekly_hours: int = Field(default=18, ge=1, le=40)

    @field_validator("mobile")
    @classmethod
    def validate_mobile(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        v = v.strip()
        if not re.fullmatch(r"[6-9][0-9]{9}", v):
            raise ValueError("Must be a 10-digit Indian mobile number starting with 6-9")
        return v

    @field_validator("faculty_code")
    @classmethod
    def uppercase_code(cls, v: str) -> str:
        return v.strip().upper()

    @field_validator("email", mode="before")
    @classmethod
    def lowercase_email(cls, v):
        if isinstance(v, str):
            return v.strip().lower()
        return v


class FacultyUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, use_enum_values=True)

    full_name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    designation: Optional[FacultyDesignation] = None
    specialisation: Optional[str] = Field(default=None, max_length=200)
    email: Optional[EmailStr] = None
    mobile: Optional[str] = None
    max_weekly_hours: Optional[int] = Field(default=None, ge=1, le=40)
    is_active: Optional[bool] = None

    @field_validator("mobile")
    @classmethod
    def validate_mobile(cls, v):
        if v is None:
            return v
        v = v.strip()
        if not re.fullmatch(r"[6-9][0-9]{9}", v):
            raise ValueError("Must be a 10-digit Indian mobile number starting with 6-9")
        return v

    @model_validator(mode="after")
    def at_least_one_field(self):
        if all(getattr(self, f) is None for f in self.model_fields):
            raise ValueError("Update payload must contain at least one field")
        return self


class FacultyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, use_enum_values=True)

    id: uuid.UUID
    dept_id: uuid.UUID
    faculty_code: str
    full_name: str
    designation: FacultyDesignation
    specialisation: Optional[str]
    email: str
    mobile: Optional[str]
    joining_date: Optional[date]
    max_weekly_hours: int
    is_active: bool
    photo_path: Optional[str]
    created_at: datetime


# =============================================================================
# Subject
# =============================================================================

class SubjectCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, use_enum_values=True)

    course_id: uuid.UUID = Field(..., description="FK → courses.id")
    subject_code: str    = Field(..., min_length=3, max_length=20, examples=["CS701"])
    subject_name: str    = Field(..., min_length=2, max_length=150, examples=["Machine Learning"])
    semester_number: int = Field(..., ge=1, le=14, examples=[7])
    credits: int          = Field(default=3, ge=1, le=6)
    subject_type: SubjectType = Field(default=SubjectType.THEORY)
    max_internal: Decimal = Field(default=Decimal("30"), ge=0)
    max_external: Decimal = Field(default=Decimal("70"), ge=0)
    pass_marks: Decimal   = Field(default=Decimal("40"), gt=0)

    @field_validator("subject_code")
    @classmethod
    def uppercase_code(cls, v: str) -> str:
        return v.strip().upper()

    @model_validator(mode="after")
    def pass_marks_within_total(self) -> "SubjectCreate":
        total = self.max_internal + self.max_external
        if self.pass_marks > total:
            raise ValueError(
                f"pass_marks ({self.pass_marks}) cannot exceed "
                f"max_internal + max_external ({total})"
            )
        return self


class SubjectUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, use_enum_values=True)

    subject_name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    credits: Optional[int] = Field(default=None, ge=1, le=6)
    subject_type: Optional[SubjectType] = None
    max_internal: Optional[Decimal] = Field(default=None, ge=0)
    max_external: Optional[Decimal] = Field(default=None, ge=0)
    pass_marks: Optional[Decimal] = Field(default=None, gt=0)
    is_active: Optional[bool] = None

    @model_validator(mode="after")
    def at_least_one_field(self):
        if all(getattr(self, f) is None for f in self.model_fields):
            raise ValueError("Update payload must contain at least one field")
        return self


class SubjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, use_enum_values=True)

    id: uuid.UUID
    course_id: uuid.UUID
    subject_code: str
    subject_name: str
    semester_number: int
    credits: int
    subject_type: SubjectType
    max_internal: Decimal
    max_external: Decimal
    max_total: Decimal
    pass_marks: Decimal
    is_active: bool
    created_at: datetime


# =============================================================================
# Faculty-Subject Assignment
# =============================================================================

class AssignmentCreate(BaseModel):
    model_config = ConfigDict(use_enum_values=True)

    faculty_id: uuid.UUID  = Field(..., description="FK → faculty.id")
    subject_id: uuid.UUID  = Field(..., description="FK → subjects.id")
    semester_id: uuid.UUID = Field(..., description="FK → semesters.id")
    batch_id: uuid.UUID    = Field(..., description="FK → batches.id")


class AssignmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    faculty_id: uuid.UUID
    subject_id: uuid.UUID
    semester_id: uuid.UUID
    batch_id: uuid.UUID
    assigned_at: datetime


class AssignmentDetailResponse(BaseModel):
    """Assignment with joined faculty/subject names for display."""
    id: uuid.UUID
    faculty_id: uuid.UUID
    faculty_name: str
    subject_id: uuid.UUID
    subject_code: str
    subject_name: str
    semester_id: uuid.UUID
    batch_id: uuid.UUID
    batch_name: str
    assigned_at: datetime


# =============================================================================
# Workload report
# =============================================================================

class FacultyWorkloadResponse(BaseModel):
    faculty_id: uuid.UUID
    faculty_code: str
    full_name: str
    dept_name: str
    max_weekly_hours: int
    total_assigned_slots: int
    total_hours_per_week: float
    remaining_hours: float
    is_overloaded: bool