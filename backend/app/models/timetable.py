"""
app/models/timetable.py
~~~~~~~~~~~~~~~~~~~~~~~
ORM models for the Timetable Management module.

Tables
──────
  classrooms  →  physical teaching spaces
  timetable   →  slot-based schedule with conflict detection
"""

from __future__ import annotations

import enum
import uuid
from datetime import datetime, time
from typing import TYPE_CHECKING, List, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Time,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.faculty import Faculty, Subject


# =============================================================================
# Python Enum mirrors
# =============================================================================

class DayOfWeek(str, enum.Enum):
    """Maps to PostgreSQL type ``day_of_week``"""
    MONDAY    = "monday"
    TUESDAY   = "tuesday"
    WEDNESDAY = "wednesday"
    THURSDAY  = "thursday"
    FRIDAY    = "friday"
    SATURDAY  = "saturday"


class RoomType(str, enum.Enum):
    """Maps to PostgreSQL type ``room_type``"""
    LECTURE_HALL  = "lecture_hall"
    LAB           = "lab"
    SEMINAR_HALL  = "seminar_hall"
    TUTORIAL_ROOM = "tutorial_room"


_day_of_week_pg = Enum(
    DayOfWeek, name="day_of_week", create_type=False,
    values_callable=lambda obj: [e.value for e in obj],
)
_room_type_pg = Enum(
    RoomType, name="room_type", create_type=False,
    values_callable=lambda obj: [e.value for e in obj],
)


# =============================================================================
# Classroom
# =============================================================================

class Classroom(Base):
    """ORM model for the ``classrooms`` table."""

    __tablename__ = "classrooms"

    __table_args__ = (
        UniqueConstraint("room_number", name="uq_room_number"),
        CheckConstraint("capacity BETWEEN 1 AND 2000", name="chk_capacity"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True,
        default=uuid.uuid4, server_default=func.uuid_generate_v4(),
    )
    room_number: Mapped[str] = mapped_column(String(20), nullable=False)
    building: Mapped[str] = mapped_column(String(80), nullable=False)
    floor_number: Mapped[Optional[int]] = mapped_column(SmallInteger, nullable=True)
    capacity: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    room_type: Mapped[RoomType] = mapped_column(
        _room_type_pg, nullable=False, server_default="lecture_hall",
    )
    has_projector: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false",
    )
    has_ac: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false",
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="true",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False,
        server_default=func.now(), onupdate=func.now(),
    )

    # Relationships
    timetable_slots: Mapped[List["Timetable"]] = relationship(
        "Timetable", back_populates="classroom", lazy="raise",
    )

    def __repr__(self) -> str:
        return f"<Classroom room={self.room_number!r} building={self.building!r}>"


# =============================================================================
# Timetable
# =============================================================================

class Timetable(Base):
    """
    ORM model for the ``timetable`` table.

    Conflict detection is enforced at the database level via three
    partial unique indexes (declared in schema.sql, not repeatable in
    SQLAlchemy __table_args__ in a fully portable way — see schema.sql
    for the exact DDL):

      uq_tt_faculty_slot  ON (faculty_id, day_of_week, slot_start, slot_end)  WHERE is_active
      uq_tt_room_slot     ON (classroom_id, day_of_week, slot_start, slot_end) WHERE is_active
      uq_tt_batch_slot    ON (batch_id, day_of_week, slot_start, slot_end)    WHERE is_active

    These only catch EXACT slot matches. The service layer additionally
    runs an overlap check (slot_start < new_end AND slot_end > new_start)
    to catch partial overlaps that the unique indexes cannot.
    """

    __tablename__ = "timetable"

    __table_args__ = (
        CheckConstraint("slot_end > slot_start", name="chk_slot_end_after_start"),
        Index("idx_tt_semester",  "semester_id"),
        Index("idx_tt_batch",     "batch_id"),
        Index("idx_tt_faculty",   "faculty_id"),
        Index("idx_tt_classroom", "classroom_id"),
        Index("idx_tt_day",       "day_of_week"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True,
        default=uuid.uuid4, server_default=func.uuid_generate_v4(),
    )
    semester_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("semesters.id", ondelete="CASCADE", name="fk_tt_semester"),
        nullable=False,
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("batches.id", ondelete="CASCADE", name="fk_tt_batch"),
        nullable=False,
    )
    subject_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("subjects.id", ondelete="RESTRICT", name="fk_tt_subject"),
        nullable=False,
    )
    faculty_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("faculty.id", ondelete="RESTRICT", name="fk_tt_faculty"),
        nullable=False,
    )
    classroom_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("classrooms.id", ondelete="RESTRICT", name="fk_tt_classroom"),
        nullable=False,
    )
    day_of_week: Mapped[DayOfWeek] = mapped_column(_day_of_week_pg, nullable=False)
    slot_start: Mapped[time] = mapped_column(Time, nullable=False)
    slot_end: Mapped[time] = mapped_column(Time, nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="true",
    )
    created_by: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False,
        server_default=func.now(), onupdate=func.now(),
    )

    # Relationships
    classroom: Mapped["Classroom"] = relationship(
        "Classroom", back_populates="timetable_slots", lazy="raise",
    )
    faculty: Mapped["Faculty"] = relationship(
        "Faculty", back_populates="timetable_slots", lazy="raise",
        foreign_keys=[faculty_id],
    )
    subject: Mapped["Subject"] = relationship(
        "Subject", back_populates="timetable_slots", lazy="raise",
        foreign_keys=[subject_id],
    )

    def __repr__(self) -> str:
        return (
            f"<Timetable day={self.day_of_week.value!r} "
            f"slot={self.slot_start}-{self.slot_end} "
            f"active={self.is_active}>"
        )