"""
app/schemas/attendance.py
~~~~~~~~~~~~~~~~~~~~~~~~~
Pydantic v2 schemas for the Attendance module.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.attendance import AttendanceStatus, ImportTaskStatus


# =============================================================================
# Single attendance entry
# =============================================================================

class AttendanceEntryItem(BaseModel):
    """One student's status in a bulk marking request."""
    student_id: uuid.UUID
    status: AttendanceStatus = Field(..., examples=[AttendanceStatus.PRESENT])


class AttendanceBulkCreate(BaseModel):
    """
    Mark attendance for an entire class session.
    One request covers all students in one subject on one date.
    """
    model_config = ConfigDict(use_enum_values=True)

    semester_id:     uuid.UUID = Field(..., description="FK → semesters.id")
    subject_id:      uuid.UUID = Field(..., description="FK → subjects.id")
    marked_by:       uuid.UUID = Field(..., description="FK → faculty.id")
    attendance_date: date      = Field(..., examples=["2024-09-05"])
    records: List[AttendanceEntryItem] = Field(
        ..., min_length=1, max_length=500,
        description="List of student attendance entries",
    )

    @field_validator("attendance_date")
    @classmethod
    def date_not_future(cls, v: date) -> date:
        if v > date.today():
            raise ValueError("Attendance date cannot be in the future")
        return v

    @field_validator("records")
    @classmethod
    def no_duplicate_students(cls, v: list) -> list:
        ids = [r.student_id for r in v]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate student_id entries found in records")
        return v


class AttendanceSingleCreate(BaseModel):
    """Mark attendance for a single student."""
    model_config = ConfigDict(use_enum_values=True)

    student_id:      uuid.UUID       = Field(...)
    semester_id:     uuid.UUID       = Field(...)
    subject_id:      uuid.UUID       = Field(...)
    marked_by:       uuid.UUID       = Field(...)
    attendance_date: date            = Field(...)
    status:          AttendanceStatus = Field(...)

    @field_validator("attendance_date")
    @classmethod
    def date_not_future(cls, v: date) -> date:
        if v > date.today():
            raise ValueError("Attendance date cannot be in the future")
        return v


# =============================================================================
# Correction
# =============================================================================

class AttendanceCorrectionRequest(BaseModel):
    model_config = ConfigDict(use_enum_values=True)

    new_status:        AttendanceStatus = Field(...)
    correction_reason: str             = Field(..., min_length=5, max_length=500)
    corrected_by:      uuid.UUID       = Field(..., description="FK → faculty.id")


# =============================================================================
# Response
# =============================================================================

class AttendanceRecordResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, use_enum_values=True)

    id:               uuid.UUID
    student_id:       uuid.UUID
    semester_id:      uuid.UUID
    subject_id:       uuid.UUID
    marked_by:        uuid.UUID
    attendance_date:  date
    status:           AttendanceStatus
    is_corrected:     bool
    correction_reason: Optional[str]
    corrected_by:     Optional[uuid.UUID]
    corrected_at:     Optional[datetime]
    created_at:       datetime
    updated_at:       datetime


class BulkAttendanceResult(BaseModel):
    """Result of a bulk attendance marking operation."""
    inserted:  int
    updated:   int
    skipped:   int
    errors:    List[dict] = []
    date:      date
    subject_id: uuid.UUID
    semester_id: uuid.UUID


# =============================================================================
# Student attendance summary (per subject)
# =============================================================================

class SubjectAttendanceSummary(BaseModel):
    """Attendance percentage for one student in one subject."""
    subject_id:      uuid.UUID
    subject_code:    str
    subject_name:    str
    total_classes:   int
    present_count:   int
    absent_count:    int
    leave_count:     int
    attendance_pct:  float
    is_defaulter:    bool   # below threshold


class StudentAttendanceReport(BaseModel):
    """Full attendance report for one student across all subjects."""
    student_id:       uuid.UUID
    admission_number: str
    full_name:        str
    semester_id:      uuid.UUID
    threshold_pct:    float
    subjects:         List[SubjectAttendanceSummary]
    overall_pct:      float


# =============================================================================
# Absentee report
# =============================================================================

class AbsenteeEntry(BaseModel):
    student_id:       uuid.UUID
    admission_number: str
    full_name:        str
    subject_id:       uuid.UUID
    subject_code:     str
    attendance_date:  date
    status:           str


class AbsenteeReport(BaseModel):
    date:      date
    absentees: List[AbsenteeEntry]
    total:     int


# =============================================================================
# Defaulter report
# =============================================================================

class DefaulterEntry(BaseModel):
    student_id:       uuid.UUID
    admission_number: str
    full_name:        str
    subject_id:       uuid.UUID
    subject_code:     str
    subject_name:     str
    total_classes:    int
    present_count:    int
    attendance_pct:   float
    shortage:         float   # how many classes short of threshold


# =============================================================================
# CSV Upload
# =============================================================================

class CSVUploadResponse(BaseModel):
    """Returned immediately when a CSV is submitted for processing."""
    task_id:     str
    file_name:   str
    status:      ImportTaskStatus
    message:     str


class ImportStatusResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, use_enum_values=True)

    id:             uuid.UUID
    task_id:        str
    status:         ImportTaskStatus
    total_rows:     Optional[int]
    processed_rows: int
    success_rows:   int
    error_rows:     int
    error_detail:   Optional[dict]
    started_at:     Optional[datetime]
    completed_at:   Optional[datetime]
    created_at:     datetime