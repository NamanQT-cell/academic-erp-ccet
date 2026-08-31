"""
app/routers/timetable.py
~~~~~~~~~~~~~~~~~~~~~~~~
FastAPI router for the Timetable Management module.

Endpoint map
────────────
  Classrooms
    POST   /timetable/classrooms              Create classroom
    GET    /timetable/classrooms              List classrooms

  Timetable Slots
    POST   /timetable/slots                   Create a slot (with conflict check)
    GET    /timetable                         Full timetable (filterable)
    GET    /timetable/department/{dept_id}    Department timetable
    GET    /timetable/faculty/{faculty_id}    Faculty timetable
    GET    /timetable/classroom/{room_id}     Classroom utilization
    PUT    /timetable/slots/{id}              Update a slot (re-checks conflicts)
    DELETE /timetable/slots/{id}              Soft-delete (deactivate) a slot

Conflict detection
───────────────────
Three types of conflicts are checked BEFORE every insert/update:
  1. Faculty double-booking — same faculty, overlapping time, same day
  2. Room double-booking    — same classroom, overlapping time, same day
  3. Batch double-booking   — same batch, overlapping time, same day

The overlap check uses the standard interval-overlap formula:
    existing.start < new.end  AND  existing.end > new.start
This correctly catches partial overlaps, not just exact slot matches.
"""

from __future__ import annotations

import logging
import uuid
from datetime import time
from typing import List, Optional, Sequence

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import and_, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictException, NotFoundException
from app.core.responses import success_response
from app.database import get_db
from app.models.timetable import Classroom, DayOfWeek, Timetable
from app.schemas.timetable import (
    ClassroomCreate,
    ClassroomResponse,
    ConflictCheckResult,
    ConflictDetail,
    TimetableSlotCreate,
    TimetableSlotResponse,
    TimetableSlotUpdate,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/timetable", tags=["Timetable Management"])


# =============================================================================
# TimetableService
# =============================================================================

class TimetableService:

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    # ── Classrooms ────────────────────────────────────────────────────────────

    async def create_classroom(self, payload: ClassroomCreate) -> Classroom:
        from app.core.exceptions import AlreadyExistsException

        existing = await self.db.execute(
            select(Classroom).where(Classroom.room_number == payload.room_number)
        )
        if existing.scalar_one_or_none():
            raise AlreadyExistsException(
                f"Classroom already exists: {payload.room_number}"
            )

        classroom = Classroom(
            room_number=payload.room_number,
            building=payload.building,
            floor_number=payload.floor_number,
            capacity=payload.capacity,
            room_type=payload.room_type,
            has_projector=payload.has_projector,
            has_ac=payload.has_ac,
        )
        self.db.add(classroom)
        await self.db.flush()
        await self.db.refresh(classroom)
        return classroom

    async def list_classrooms(
        self, active_only: bool = True
    ) -> Sequence[Classroom]:
        stmt = select(Classroom)
        if active_only:
            stmt = stmt.where(Classroom.is_active.is_(True))
        result = await self.db.execute(stmt.order_by(Classroom.room_number))
        return result.scalars().all()

    # ── Conflict detection ───────────────────────────────────────────────────

    async def check_conflicts(
        self,
        day_of_week: DayOfWeek,
        slot_start: time,
        slot_end: time,
        faculty_id: uuid.UUID,
        classroom_id: uuid.UUID,
        batch_id: uuid.UUID,
        exclude_slot_id: Optional[uuid.UUID] = None,
    ) -> ConflictCheckResult:
        """
        Check all three conflict types for a proposed slot.

        Overlap formula: existing.slot_start < new.slot_end
                      AND existing.slot_end   > new.slot_start
        This catches exact matches, partial overlaps, and fully-contained
        overlaps — not just identical start/end times.
        """
        conflicts: List[ConflictDetail] = []

        base_conditions = [
            Timetable.day_of_week == day_of_week,
            Timetable.is_active.is_(True),
            Timetable.slot_start < slot_end,
            Timetable.slot_end > slot_start,
        ]
        if exclude_slot_id:
            base_conditions.append(Timetable.id != exclude_slot_id)

        # ── Faculty conflict ──────────────────────────────────────────────────
        faculty_result = await self.db.execute(
            select(Timetable, text("subjects.subject_code"))
            .select_from(Timetable)
            .join(text("subjects"), text("subjects.id = timetable.subject_id"))
            .where(
                and_(*base_conditions, Timetable.faculty_id == faculty_id)
            )
        )
        for row in faculty_result.all():
            slot, subject_code = row
            conflicts.append(ConflictDetail(
                conflict_type="faculty",
                message=(
                    f"Faculty already teaching '{subject_code}' on "
                    f"{day_of_week.value} {slot.slot_start}-{slot.slot_end}"
                ),
                conflicting_slot_id=slot.id,
                conflicting_subject=subject_code,
            ))

        # ── Room conflict ─────────────────────────────────────────────────────
        room_result = await self.db.execute(
            select(Timetable, text("subjects.subject_code"))
            .select_from(Timetable)
            .join(text("subjects"), text("subjects.id = timetable.subject_id"))
            .where(
                and_(*base_conditions, Timetable.classroom_id == classroom_id)
            )
        )
        for row in room_result.all():
            slot, subject_code = row
            conflicts.append(ConflictDetail(
                conflict_type="room",
                message=(
                    f"Room already booked for '{subject_code}' on "
                    f"{day_of_week.value} {slot.slot_start}-{slot.slot_end}"
                ),
                conflicting_slot_id=slot.id,
                conflicting_subject=subject_code,
            ))

        # ── Batch conflict ────────────────────────────────────────────────────
        batch_result = await self.db.execute(
            select(Timetable, text("subjects.subject_code"))
            .select_from(Timetable)
            .join(text("subjects"), text("subjects.id = timetable.subject_id"))
            .where(
                and_(*base_conditions, Timetable.batch_id == batch_id)
            )
        )
        for row in batch_result.all():
            slot, subject_code = row
            conflicts.append(ConflictDetail(
                conflict_type="batch",
                message=(
                    f"Batch already has '{subject_code}' scheduled on "
                    f"{day_of_week.value} {slot.slot_start}-{slot.slot_end}"
                ),
                conflicting_slot_id=slot.id,
                conflicting_subject=subject_code,
            ))

        return ConflictCheckResult(
            has_conflict=len(conflicts) > 0,
            conflicts=conflicts,
        )

    # ── Create slot ───────────────────────────────────────────────────────────

    async def create_slot(self, payload: TimetableSlotCreate) -> Timetable:
        conflict_result = await self.check_conflicts(
            day_of_week=payload.day_of_week,
            slot_start=payload.slot_start,
            slot_end=payload.slot_end,
            faculty_id=payload.faculty_id,
            classroom_id=payload.classroom_id,
            batch_id=payload.batch_id,
        )

        if conflict_result.has_conflict:
            raise ConflictException(
                "Timetable scheduling conflict detected",
                detail={"conflicts": [c.model_dump() for c in conflict_result.conflicts]},
            )

        slot = Timetable(
            semester_id=payload.semester_id,
            batch_id=payload.batch_id,
            subject_id=payload.subject_id,
            faculty_id=payload.faculty_id,
            classroom_id=payload.classroom_id,
            day_of_week=payload.day_of_week,
            slot_start=payload.slot_start,
            slot_end=payload.slot_end,
            created_by=payload.created_by,
        )
        self.db.add(slot)
        await self.db.flush()
        await self.db.refresh(slot)
        logger.info(
            "Timetable slot created: day=%s %s-%s faculty=%s",
            payload.day_of_week.value, payload.slot_start, payload.slot_end,
            payload.faculty_id,
        )
        return slot

    # ── Update slot ───────────────────────────────────────────────────────────

    async def update_slot(
        self, slot_id: uuid.UUID, payload: TimetableSlotUpdate
    ) -> Timetable:
        slot = await self.db.get(Timetable, slot_id)
        if not slot or not slot.is_active:
            raise NotFoundException(f"Timetable slot not found: {slot_id}")

        # Build the proposed new values (fall back to existing if not changed)
        new_day        = payload.day_of_week  or slot.day_of_week
        new_start      = payload.slot_start   or slot.slot_start
        new_end        = payload.slot_end     or slot.slot_end
        new_faculty    = payload.faculty_id   or slot.faculty_id
        new_classroom  = payload.classroom_id or slot.classroom_id

        conflict_result = await self.check_conflicts(
            day_of_week=new_day,
            slot_start=new_start,
            slot_end=new_end,
            faculty_id=new_faculty,
            classroom_id=new_classroom,
            batch_id=slot.batch_id,
            exclude_slot_id=slot_id,   # don't conflict with itself
        )

        if conflict_result.has_conflict:
            raise ConflictException(
                "Update would create a scheduling conflict",
                detail={"conflicts": [c.model_dump() for c in conflict_result.conflicts]},
            )

        if payload.classroom_id:
            slot.classroom_id = payload.classroom_id
        if payload.faculty_id:
            slot.faculty_id = payload.faculty_id
        if payload.day_of_week:
            slot.day_of_week = payload.day_of_week
        if payload.slot_start:
            slot.slot_start = payload.slot_start
        if payload.slot_end:
            slot.slot_end = payload.slot_end

        await self.db.flush()
        await self.db.refresh(slot)
        return slot

    # ── Soft delete ───────────────────────────────────────────────────────────

    async def deactivate_slot(self, slot_id: uuid.UUID) -> None:
        slot = await self.db.get(Timetable, slot_id)
        if not slot:
            raise NotFoundException(f"Timetable slot not found: {slot_id}")
        slot.is_active = False
        await self.db.flush()

    # ── Retrieval queries ─────────────────────────────────────────────────────

    async def get_timetable(
        self,
        semester_id: Optional[uuid.UUID] = None,
        batch_id: Optional[uuid.UUID] = None,
        day_of_week: Optional[DayOfWeek] = None,
    ) -> List[dict]:
        conditions = ["t.is_active = TRUE"]
        params: dict = {}

        if semester_id:
            conditions.append("t.semester_id = :semester_id")
            params["semester_id"] = str(semester_id)
        if batch_id:
            conditions.append("t.batch_id = :batch_id")
            params["batch_id"] = str(batch_id)
        if day_of_week:
            conditions.append("t.day_of_week = :day_of_week")
            params["day_of_week"] = day_of_week.value

        where = " AND ".join(conditions)

        result = await self.db.execute(
            text(f"""
                SELECT
                    t.id, t.day_of_week, t.slot_start, t.slot_end,
                    t.subject_id, sub.subject_code, sub.subject_name,
                    t.faculty_id, f.full_name AS faculty_name,
                    t.classroom_id, c.room_number,
                    t.batch_id, b.batch_name
                FROM timetable t
                JOIN subjects sub  ON sub.id = t.subject_id
                JOIN faculty f     ON f.id   = t.faculty_id
                JOIN classrooms c  ON c.id   = t.classroom_id
                JOIN batches b     ON b.id   = t.batch_id
                WHERE {where}
                ORDER BY
                    CASE t.day_of_week
                        WHEN 'monday' THEN 1 WHEN 'tuesday' THEN 2
                        WHEN 'wednesday' THEN 3 WHEN 'thursday' THEN 4
                        WHEN 'friday' THEN 5 WHEN 'saturday' THEN 6
                    END,
                    t.slot_start
            """),
            params,
        )
        return [dict(r._mapping) for r in result.fetchall()]

    async def get_department_timetable(self, dept_id: uuid.UUID) -> List[dict]:
        result = await self.db.execute(
            text("""
                SELECT
                    t.id, t.day_of_week, t.slot_start, t.slot_end,
                    t.subject_id, sub.subject_code, sub.subject_name,
                    t.faculty_id, f.full_name AS faculty_name,
                    t.classroom_id, c.room_number,
                    t.batch_id, b.batch_name
                FROM timetable t
                JOIN subjects sub  ON sub.id = t.subject_id
                JOIN faculty f     ON f.id   = t.faculty_id
                JOIN classrooms c  ON c.id   = t.classroom_id
                JOIN batches b     ON b.id   = t.batch_id
                WHERE b.dept_id = :dept_id AND t.is_active = TRUE
                ORDER BY
                    CASE t.day_of_week
                        WHEN 'monday' THEN 1 WHEN 'tuesday' THEN 2
                        WHEN 'wednesday' THEN 3 WHEN 'thursday' THEN 4
                        WHEN 'friday' THEN 5 WHEN 'saturday' THEN 6
                    END,
                    t.slot_start
            """),
            {"dept_id": str(dept_id)},
        )
        return [dict(r._mapping) for r in result.fetchall()]

    async def get_faculty_timetable(self, faculty_id: uuid.UUID) -> List[dict]:
        result = await self.db.execute(
            text("""
                SELECT
                    t.id, t.day_of_week, t.slot_start, t.slot_end,
                    t.subject_id, sub.subject_code, sub.subject_name,
                    t.classroom_id, c.room_number,
                    t.batch_id, b.batch_name
                FROM timetable t
                JOIN subjects sub  ON sub.id = t.subject_id
                JOIN classrooms c  ON c.id   = t.classroom_id
                JOIN batches b     ON b.id   = t.batch_id
                WHERE t.faculty_id = :faculty_id AND t.is_active = TRUE
                ORDER BY
                    CASE t.day_of_week
                        WHEN 'monday' THEN 1 WHEN 'tuesday' THEN 2
                        WHEN 'wednesday' THEN 3 WHEN 'thursday' THEN 4
                        WHEN 'friday' THEN 5 WHEN 'saturday' THEN 6
                    END,
                    t.slot_start
            """),
            {"faculty_id": str(faculty_id)},
        )
        return [dict(r._mapping) for r in result.fetchall()]

    async def get_classroom_timetable(self, classroom_id: uuid.UUID) -> List[dict]:
        result = await self.db.execute(
            text("""
                SELECT
                    t.id, t.day_of_week, t.slot_start, t.slot_end,
                    t.subject_id, sub.subject_code, sub.subject_name,
                    t.faculty_id, f.full_name AS faculty_name,
                    t.batch_id, b.batch_name
                FROM timetable t
                JOIN subjects sub  ON sub.id = t.subject_id
                JOIN faculty f     ON f.id   = t.faculty_id
                JOIN batches b     ON b.id   = t.batch_id
                WHERE t.classroom_id = :classroom_id AND t.is_active = TRUE
                ORDER BY
                    CASE t.day_of_week
                        WHEN 'monday' THEN 1 WHEN 'tuesday' THEN 2
                        WHEN 'wednesday' THEN 3 WHEN 'thursday' THEN 4
                        WHEN 'friday' THEN 5 WHEN 'saturday' THEN 6
                    END,
                    t.slot_start
            """),
            {"classroom_id": str(classroom_id)},
        )
        return [dict(r._mapping) for r in result.fetchall()]


# =============================================================================
# Dependency
# =============================================================================

async def get_timetable_service(db: AsyncSession = Depends(get_db)) -> TimetableService:
    return TimetableService(db)


# =============================================================================
# Routes — Classrooms
# =============================================================================

@router.post(
    "/classrooms",
    status_code=status.HTTP_201_CREATED,
    summary="Create a classroom",
)
async def create_classroom(
    payload: ClassroomCreate,
    service: TimetableService = Depends(get_timetable_service),
) -> dict:
    classroom = await service.create_classroom(payload)
    return success_response(
        data=ClassroomResponse.model_validate(classroom),
        message="Classroom created successfully",
    )


@router.get("/classrooms", summary="List classrooms")
async def list_classrooms(
    active_only: bool = Query(default=True),
    service: TimetableService = Depends(get_timetable_service),
) -> dict:
    classrooms = await service.list_classrooms(active_only=active_only)
    return success_response(
        data=[ClassroomResponse.model_validate(c) for c in classrooms],
        message=f"{len(classrooms)} classroom(s) found",
    )


# =============================================================================
# Routes — Timetable Slots
# =============================================================================

@router.post(
    "/slots",
    status_code=status.HTTP_201_CREATED,
    summary="Create a timetable slot (runs conflict detection)",
)
async def create_slot(
    payload: TimetableSlotCreate,
    service: TimetableService = Depends(get_timetable_service),
) -> dict:
    """
    Create a new timetable slot.

    **Conflict detection** runs automatically before insert. Returns `409`
    if the faculty, classroom, or batch is already booked during an
    overlapping time on the same day.
    """
    slot = await service.create_slot(payload)
    return success_response(
        data=TimetableSlotResponse.model_validate(slot),
        message="Timetable slot created successfully",
    )


@router.get("", summary="Get full timetable (filterable)")
async def get_timetable(
    semester_id: Optional[uuid.UUID] = Query(default=None),
    batch_id: Optional[uuid.UUID]    = Query(default=None),
    day_of_week: Optional[DayOfWeek] = Query(default=None),
    service: TimetableService = Depends(get_timetable_service),
) -> dict:
    slots = await service.get_timetable(
        semester_id=semester_id, batch_id=batch_id, day_of_week=day_of_week,
    )
    return success_response(
        data=slots,
        message=f"{len(slots)} timetable slot(s) found",
    )


@router.get("/department/{dept_id}", summary="Department timetable")
async def get_department_timetable(
    dept_id: uuid.UUID,
    service: TimetableService = Depends(get_timetable_service),
) -> dict:
    slots = await service.get_department_timetable(dept_id)
    return success_response(
        data=slots,
        message=f"{len(slots)} slot(s) for department",
    )


@router.get("/faculty/{faculty_id}", summary="Faculty timetable")
async def get_faculty_timetable(
    faculty_id: uuid.UUID,
    service: TimetableService = Depends(get_timetable_service),
) -> dict:
    slots = await service.get_faculty_timetable(faculty_id)
    return success_response(
        data=slots,
        message=f"{len(slots)} slot(s) for faculty",
    )


@router.get("/classroom/{classroom_id}", summary="Classroom utilization")
async def get_classroom_timetable(
    classroom_id: uuid.UUID,
    service: TimetableService = Depends(get_timetable_service),
) -> dict:
    slots = await service.get_classroom_timetable(classroom_id)
    return success_response(
        data=slots,
        message=f"{len(slots)} slot(s) for classroom",
    )


@router.put("/slots/{slot_id}", summary="Update a timetable slot")
async def update_slot(
    slot_id: uuid.UUID,
    payload: TimetableSlotUpdate,
    service: TimetableService = Depends(get_timetable_service),
) -> dict:
    """
    Update a timetable slot. Re-runs conflict detection against all
    OTHER active slots (excluding this one) before applying changes.
    """
    slot = await service.update_slot(slot_id, payload)
    return success_response(
        data=TimetableSlotResponse.model_validate(slot),
        message="Timetable slot updated successfully",
    )


@router.delete("/slots/{slot_id}", summary="Deactivate a timetable slot")
async def delete_slot(
    slot_id: uuid.UUID,
    service: TimetableService = Depends(get_timetable_service),
) -> dict:
    await service.deactivate_slot(slot_id)
    return success_response(
        data={"slot_id": str(slot_id), "is_active": False},
        message="Timetable slot deactivated",
    )