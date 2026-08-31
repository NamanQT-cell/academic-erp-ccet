"""
app/schemas/timetable.py
~~~~~~~~~~~~~~~~~~~~~~~~
Pydantic v2 schemas for the Timetable Management module.
"""

from __future__ import annotations

import uuid
from datetime import datetime, time
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.timetable import DayOfWeek, RoomType


# =============================================================================
# Classroom
# =============================================================================

class ClassroomCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, use_enum_values=True)

    room_number: str = Field(..., min_length=2, max_length=20, examples=["A101"])
    building: str     = Field(..., min_length=2, max_length=80, examples=["Block A"])
    floor_number: Optional[int] = Field(default=None, ge=0, le=50)
    capacity: int     = Field(..., ge=1, le=2000, examples=[60])
    room_type: RoomType = Field(default=RoomType.LECTURE_HALL)
    has_projector: bool = Field(default=False)
    has_ac: bool         = Field(default=False)


class ClassroomResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, use_enum_values=True)

    id: uuid.UUID
    room_number: str
    building: str
    floor_number: Optional[int]
    capacity: int
    room_type: RoomType
    has_projector: bool
    has_ac: bool
    is_active: bool
    created_at: datetime


# =============================================================================
# Timetable Slot
# =============================================================================

class TimetableSlotCreate(BaseModel):
    model_config = ConfigDict(use_enum_values=True)

    semester_id: uuid.UUID  = Field(..., description="FK → semesters.id")
    batch_id: uuid.UUID     = Field(..., description="FK → batches.id")
    subject_id: uuid.UUID   = Field(..., description="FK → subjects.id")
    faculty_id: uuid.UUID   = Field(..., description="FK → faculty.id")
    classroom_id: uuid.UUID = Field(..., description="FK → classrooms.id")
    day_of_week: DayOfWeek  = Field(..., examples=[DayOfWeek.MONDAY])
    slot_start: time        = Field(..., examples=["09:00:00"])
    slot_end: time          = Field(..., examples=["10:00:00"])
    created_by: Optional[str] = Field(default=None, max_length=80)

    @model_validator(mode="after")
    def end_after_start(self) -> "TimetableSlotCreate":
        if self.slot_end <= self.slot_start:
            raise ValueError("slot_end must be after slot_start")

        # Minimum 30-minute duration
        start_minutes = self.slot_start.hour * 60 + self.slot_start.minute
        end_minutes   = self.slot_end.hour * 60 + self.slot_end.minute
        if end_minutes - start_minutes < 30:
            raise ValueError("Slot duration must be at least 30 minutes")

        return self


class TimetableSlotUpdate(BaseModel):
    model_config = ConfigDict(use_enum_values=True)

    classroom_id: Optional[uuid.UUID] = None
    faculty_id: Optional[uuid.UUID]   = None
    day_of_week: Optional[DayOfWeek]  = None
    slot_start: Optional[time]        = None
    slot_end: Optional[time]          = None

    @model_validator(mode="after")
    def end_after_start_if_both(self) -> "TimetableSlotUpdate":
        if self.slot_start and self.slot_end and self.slot_end <= self.slot_start:
            raise ValueError("slot_end must be after slot_start")
        return self


class TimetableSlotResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, use_enum_values=True)

    id: uuid.UUID
    semester_id: uuid.UUID
    batch_id: uuid.UUID
    subject_id: uuid.UUID
    faculty_id: uuid.UUID
    classroom_id: uuid.UUID
    day_of_week: DayOfWeek
    slot_start: time
    slot_end: time
    is_active: bool
    created_by: Optional[str]
    created_at: datetime


class TimetableSlotDetailResponse(BaseModel):
    """Timetable slot with joined names for display in the UI."""
    id: uuid.UUID
    day_of_week: str
    slot_start: time
    slot_end: time
    subject_id: uuid.UUID
    subject_code: str
    subject_name: str
    faculty_id: uuid.UUID
    faculty_name: str
    classroom_id: uuid.UUID
    room_number: str
    batch_id: uuid.UUID
    batch_name: str


# =============================================================================
# Conflict detection
# =============================================================================

class ConflictDetail(BaseModel):
    conflict_type: str   # "faculty" | "room" | "batch"
    message: str
    conflicting_slot_id: uuid.UUID
    conflicting_subject: Optional[str] = None


class ConflictCheckResult(BaseModel):
    has_conflict: bool
    conflicts: List[ConflictDetail] = []