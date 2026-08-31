"""
app/routers/faculty.py
~~~~~~~~~~~~~~~~~~~~~~
FastAPI router for the Faculty & Course Management module.

Endpoint map
────────────
  Faculty
    POST   /faculty                    Create faculty profile
    GET    /faculty                    List faculty (filterable)
    GET    /faculty/{id}               Get one faculty profile
    PUT    /faculty/{id}               Update faculty
    DELETE /faculty/{id}               Deactivate faculty

  Subjects
    POST   /faculty/subjects           Create subject
    GET    /faculty/subjects           List subjects (filterable)
    GET    /faculty/subjects/{id}      Get one subject
    PUT    /faculty/subjects/{id}      Update subject
    DELETE /faculty/subjects/{id}      Deactivate subject

  Assignments
    POST   /faculty/assignments        Assign faculty to subject
    GET    /faculty/assignments        List assignments (filterable)
    DELETE /faculty/assignments/{id}   Remove assignment

  Workload
    GET    /faculty/workload           Workload report (all faculty)
    GET    /faculty/{id}/workload      Workload for one faculty member
"""

from __future__ import annotations

import logging
import uuid
from typing import List, Optional, Sequence

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AlreadyExistsException, NotFoundException, ValidationException
from app.core.responses import success_response
from app.database import get_db
from app.models.faculty import Faculty, FacultySubjectAssignment, Subject
from app.schemas.faculty import (
    AssignmentCreate,
    AssignmentDetailResponse,
    AssignmentResponse,
    FacultyCreate,
    FacultyResponse,
    FacultyUpdate,
    FacultyWorkloadResponse,
    SubjectCreate,
    SubjectResponse,
    SubjectUpdate,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/faculty", tags=["Faculty & Course Management"])


# =============================================================================
# FacultyService
# =============================================================================

class FacultyService:

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    # ── Faculty ───────────────────────────────────────────────────────────────

    async def create_faculty(self, payload: FacultyCreate) -> Faculty:
        existing = await self.db.execute(
            select(Faculty).where(
                (Faculty.faculty_code == payload.faculty_code)
                | (Faculty.email == payload.email)
            )
        )
        if existing.scalar_one_or_none():
            raise AlreadyExistsException(
                "Faculty with this code or email already exists",
                detail={"faculty_code": payload.faculty_code, "email": payload.email},
            )

        faculty = Faculty(
            dept_id=payload.dept_id,
            faculty_code=payload.faculty_code,
            full_name=payload.full_name,
            designation=payload.designation,
            specialisation=payload.specialisation,
            email=payload.email,
            mobile=payload.mobile,
            joining_date=payload.joining_date,
            max_weekly_hours=payload.max_weekly_hours,
        )
        self.db.add(faculty)
        await self.db.flush()
        await self.db.refresh(faculty)
        logger.info("Faculty created: %s", faculty.faculty_code)
        return faculty

    async def list_faculty(
        self,
        dept_id: Optional[uuid.UUID] = None,
        active_only: bool = True,
    ) -> Sequence[Faculty]:
        stmt = select(Faculty)
        if active_only:
            stmt = stmt.where(Faculty.is_active.is_(True))
        if dept_id:
            stmt = stmt.where(Faculty.dept_id == dept_id)
        result = await self.db.execute(stmt.order_by(Faculty.full_name))
        return result.scalars().all()

    async def get_faculty(self, faculty_id: uuid.UUID) -> Faculty:
        faculty = await self.db.get(Faculty, faculty_id)
        if not faculty:
            raise NotFoundException(f"Faculty not found: {faculty_id}")
        return faculty

    async def update_faculty(
        self, faculty_id: uuid.UUID, payload: FacultyUpdate
    ) -> Faculty:
        faculty = await self.get_faculty(faculty_id)

        if payload.email and payload.email != faculty.email:
            clash = await self.db.execute(
                select(Faculty.id).where(
                    Faculty.email == payload.email,
                    Faculty.id != faculty_id,
                )
            )
            if clash.scalar_one_or_none():
                raise AlreadyExistsException(f"Email already in use: {payload.email}")

        for field in payload.model_fields:
            value = getattr(payload, field)
            if value is not None:
                setattr(faculty, field, value)

        await self.db.flush()
        await self.db.refresh(faculty)
        return faculty

    async def deactivate_faculty(self, faculty_id: uuid.UUID) -> None:
        faculty = await self.get_faculty(faculty_id)
        faculty.is_active = False
        await self.db.flush()

    # ── Subjects ──────────────────────────────────────────────────────────────

    async def create_subject(self, payload: SubjectCreate) -> Subject:
        existing = await self.db.execute(
            select(Subject).where(Subject.subject_code == payload.subject_code)
        )
        if existing.scalar_one_or_none():
            raise AlreadyExistsException(
                f"Subject code already exists: {payload.subject_code}"
            )

        subject = Subject(
            course_id=payload.course_id,
            subject_code=payload.subject_code,
            subject_name=payload.subject_name,
            semester_number=payload.semester_number,
            credits=payload.credits,
            subject_type=payload.subject_type,
            max_internal=payload.max_internal,
            max_external=payload.max_external,
            pass_marks=payload.pass_marks,
        )
        self.db.add(subject)
        await self.db.flush()
        await self.db.refresh(subject)
        logger.info("Subject created: %s", subject.subject_code)
        return subject

    async def list_subjects(
        self,
        course_id: Optional[uuid.UUID] = None,
        semester_number: Optional[int] = None,
        active_only: bool = True,
    ) -> Sequence[Subject]:
        stmt = select(Subject)
        if active_only:
            stmt = stmt.where(Subject.is_active.is_(True))
        if course_id:
            stmt = stmt.where(Subject.course_id == course_id)
        if semester_number:
            stmt = stmt.where(Subject.semester_number == semester_number)
        result = await self.db.execute(stmt.order_by(Subject.subject_code))
        return result.scalars().all()

    async def get_subject(self, subject_id: uuid.UUID) -> Subject:
        subject = await self.db.get(Subject, subject_id)
        if not subject:
            raise NotFoundException(f"Subject not found: {subject_id}")
        return subject

    async def update_subject(
        self, subject_id: uuid.UUID, payload: SubjectUpdate
    ) -> Subject:
        subject = await self.get_subject(subject_id)
        for field in payload.model_fields:
            value = getattr(payload, field)
            if value is not None:
                setattr(subject, field, value)
        await self.db.flush()
        await self.db.refresh(subject)
        return subject

    async def deactivate_subject(self, subject_id: uuid.UUID) -> None:
        subject = await self.get_subject(subject_id)
        subject.is_active = False
        await self.db.flush()

    # ── Assignments ───────────────────────────────────────────────────────────

    async def create_assignment(
        self, payload: AssignmentCreate
    ) -> FacultySubjectAssignment:
        # Verify faculty and subject exist and are active
        faculty = await self.db.get(Faculty, payload.faculty_id)
        if not faculty or not faculty.is_active:
            raise NotFoundException(f"Active faculty not found: {payload.faculty_id}")

        subject = await self.db.get(Subject, payload.subject_id)
        if not subject or not subject.is_active:
            raise NotFoundException(f"Active subject not found: {payload.subject_id}")

        # Check for existing assignment (unique constraint on subject+sem+batch)
        existing = await self.db.execute(
            select(FacultySubjectAssignment).where(
                FacultySubjectAssignment.subject_id  == payload.subject_id,
                FacultySubjectAssignment.semester_id == payload.semester_id,
                FacultySubjectAssignment.batch_id    == payload.batch_id,
            )
        )
        if existing.scalar_one_or_none():
            raise AlreadyExistsException(
                "This subject is already assigned for this semester/batch. "
                "Remove the existing assignment first to reassign.",
            )

        assignment = FacultySubjectAssignment(
            faculty_id=payload.faculty_id,
            subject_id=payload.subject_id,
            semester_id=payload.semester_id,
            batch_id=payload.batch_id,
        )
        self.db.add(assignment)
        await self.db.flush()
        await self.db.refresh(assignment)
        logger.info(
            "Assignment created: faculty=%s subject=%s",
            payload.faculty_id, payload.subject_id,
        )
        return assignment

    async def list_assignments(
        self,
        faculty_id: Optional[uuid.UUID] = None,
        subject_id: Optional[uuid.UUID] = None,
        semester_id: Optional[uuid.UUID] = None,
        batch_id: Optional[uuid.UUID] = None,
    ) -> List[dict]:
        conditions = []
        params: dict = {}

        if faculty_id:
            conditions.append("fsa.faculty_id = :faculty_id")
            params["faculty_id"] = str(faculty_id)
        if subject_id:
            conditions.append("fsa.subject_id = :subject_id")
            params["subject_id"] = str(subject_id)
        if semester_id:
            conditions.append("fsa.semester_id = :semester_id")
            params["semester_id"] = str(semester_id)
        if batch_id:
            conditions.append("fsa.batch_id = :batch_id")
            params["batch_id"] = str(batch_id)

        where_clause = ("WHERE " + " AND ".join(conditions)) if conditions else ""

        result = await self.db.execute(
            text(f"""
                SELECT
                    fsa.id, fsa.faculty_id, f.full_name AS faculty_name,
                    fsa.subject_id, sub.subject_code, sub.subject_name,
                    fsa.semester_id, fsa.batch_id, b.batch_name,
                    fsa.assigned_at
                FROM faculty_subject_assignments fsa
                JOIN faculty f    ON f.id   = fsa.faculty_id
                JOIN subjects sub ON sub.id = fsa.subject_id
                JOIN batches b    ON b.id   = fsa.batch_id
                {where_clause}
                ORDER BY sub.subject_code
            """),
            params,
        )
        return [dict(r._mapping) for r in result.fetchall()]

    async def remove_assignment(self, assignment_id: uuid.UUID) -> None:
        assignment = await self.db.get(FacultySubjectAssignment, assignment_id)
        if not assignment:
            raise NotFoundException(f"Assignment not found: {assignment_id}")
        await self.db.delete(assignment)
        await self.db.flush()

    # ── Workload ──────────────────────────────────────────────────────────────

    async def get_workload_report(
        self, faculty_id: Optional[uuid.UUID] = None
    ) -> List[FacultyWorkloadResponse]:
        """
        Computes total scheduled hours per week for each faculty member
        based on their active timetable slots.
        """
        condition = "AND f.id = :faculty_id" if faculty_id else ""
        params: dict = {"faculty_id": str(faculty_id)} if faculty_id else {}

        result = await self.db.execute(
            text(f"""
                SELECT
                    f.id            AS faculty_id,
                    f.faculty_code,
                    f.full_name,
                    d.dept_name,
                    f.max_weekly_hours,
                    COUNT(t.id)     AS total_assigned_slots,
                    ROUND(
                        COALESCE(SUM(
                            EXTRACT(EPOCH FROM (t.slot_end - t.slot_start)) / 3600.0
                        ), 0)::NUMERIC, 2
                    )               AS total_hours_per_week
                FROM faculty f
                JOIN departments d ON d.id = f.dept_id
                LEFT JOIN timetable t
                    ON t.faculty_id = f.id AND t.is_active = TRUE
                WHERE f.is_active = TRUE
                {condition}
                GROUP BY f.id, f.faculty_code, f.full_name, d.dept_name, f.max_weekly_hours
                ORDER BY f.full_name
            """),
            params,
        )
        rows = result.fetchall()

        reports = []
        for row in rows:
            total_hours = float(row.total_hours_per_week or 0)
            remaining = float(row.max_weekly_hours) - total_hours
            reports.append(FacultyWorkloadResponse(
                faculty_id=row.faculty_id,
                faculty_code=row.faculty_code,
                full_name=row.full_name,
                dept_name=row.dept_name,
                max_weekly_hours=row.max_weekly_hours,
                total_assigned_slots=row.total_assigned_slots,
                total_hours_per_week=total_hours,
                remaining_hours=remaining,
                is_overloaded=remaining < 0,
            ))
        return reports


# =============================================================================
# Dependency
# =============================================================================

async def get_faculty_service(db: AsyncSession = Depends(get_db)) -> FacultyService:
    return FacultyService(db)


# =============================================================================
# Routes — Faculty
# =============================================================================

@router.post("", status_code=status.HTTP_201_CREATED, summary="Create faculty profile")
async def create_faculty(
    payload: FacultyCreate,
    service: FacultyService = Depends(get_faculty_service),
) -> dict:
    faculty = await service.create_faculty(payload)
    return success_response(
        data=FacultyResponse.model_validate(faculty),
        message="Faculty profile created successfully",
    )


@router.get("", summary="List faculty members")
async def list_faculty(
    dept_id: Optional[uuid.UUID] = Query(default=None),
    active_only: bool = Query(default=True),
    service: FacultyService = Depends(get_faculty_service),
) -> dict:
    faculty_list = await service.list_faculty(dept_id=dept_id, active_only=active_only)
    return success_response(
        data=[FacultyResponse.model_validate(f) for f in faculty_list],
        message=f"{len(faculty_list)} faculty member(s) found",
    )


@router.get("/workload", summary="Workload report for all faculty")
async def get_all_workload(
    service: FacultyService = Depends(get_faculty_service),
) -> dict:
    """
    Returns scheduled hours per week for every active faculty member,
    compared against their max_weekly_hours limit.
    """
    report = await service.get_workload_report()
    return success_response(
        data=[r.model_dump() for r in report],
        message=f"Workload report for {len(report)} faculty member(s)",
    )
# =============================================================================
# Routes — Subjects
# =============================================================================

@router.post("/subjects", status_code=status.HTTP_201_CREATED, summary="Create subject")
async def create_subject(
    payload: SubjectCreate,
    service: FacultyService = Depends(get_faculty_service),
) -> dict:
    subject = await service.create_subject(payload)
    return success_response(
        data=SubjectResponse.model_validate(subject),
        message="Subject created successfully",
    )


@router.get("/subjects", summary="List subjects")
async def list_subjects(
    course_id: Optional[uuid.UUID] = Query(default=None),
    semester_number: Optional[int] = Query(default=None, ge=1, le=14),
    active_only: bool = Query(default=True),
    service: FacultyService = Depends(get_faculty_service),
) -> dict:
    subjects = await service.list_subjects(
        course_id=course_id, semester_number=semester_number, active_only=active_only,
    )
    return success_response(
        data=[SubjectResponse.model_validate(s) for s in subjects],
        message=f"{len(subjects)} subject(s) found",
    )


@router.get("/subjects/{subject_id}", summary="Get one subject")
async def get_subject(
    subject_id: uuid.UUID,
    service: FacultyService = Depends(get_faculty_service),
) -> dict:
    subject = await service.get_subject(subject_id)
    return success_response(
        data=SubjectResponse.model_validate(subject),
        message="Subject retrieved",
    )


@router.put("/subjects/{subject_id}", summary="Update subject")
async def update_subject(
    subject_id: uuid.UUID,
    payload: SubjectUpdate,
    service: FacultyService = Depends(get_faculty_service),
) -> dict:
    subject = await service.update_subject(subject_id, payload)
    return success_response(
        data=SubjectResponse.model_validate(subject),
        message="Subject updated",
    )


@router.delete("/subjects/{subject_id}", summary="Deactivate subject")
async def deactivate_subject(
    subject_id: uuid.UUID,
    service: FacultyService = Depends(get_faculty_service),
) -> dict:
    await service.deactivate_subject(subject_id)
    return success_response(
        data={"subject_id": str(subject_id), "is_active": False},
        message="Subject deactivated",
    )


# =============================================================================
# Routes — Assignments
# =============================================================================

@router.post(
    "/assignments",
    status_code=status.HTTP_201_CREATED,
    summary="Assign a faculty member to teach a subject",
)
async def create_assignment(
    payload: AssignmentCreate,
    service: FacultyService = Depends(get_faculty_service),
) -> dict:
    assignment = await service.create_assignment(payload)
    return success_response(
        data=AssignmentResponse.model_validate(assignment),
        message="Faculty assigned to subject successfully",
    )


@router.get("/assignments", summary="List course assignments")
async def list_assignments(
    faculty_id: Optional[uuid.UUID]  = Query(default=None),
    subject_id: Optional[uuid.UUID]  = Query(default=None),
    semester_id: Optional[uuid.UUID] = Query(default=None),
    batch_id: Optional[uuid.UUID]    = Query(default=None),
    service: FacultyService = Depends(get_faculty_service),
) -> dict:
    assignments = await service.list_assignments(
        faculty_id=faculty_id,
        subject_id=subject_id,
        semester_id=semester_id,
        batch_id=batch_id,
    )
    return success_response(
        data=assignments,
        message=f"{len(assignments)} assignment(s) found",
    )


@router.delete("/assignments/{assignment_id}", summary="Remove a course assignment")
async def remove_assignment(
    assignment_id: uuid.UUID,
    service: FacultyService = Depends(get_faculty_service),
) -> dict:
    await service.remove_assignment(assignment_id)
    return success_response(
        data={"assignment_id": str(assignment_id), "removed": True},
        message="Assignment removed successfully",
    )

@router.get("/{faculty_id}", summary="Get faculty profile")
async def get_faculty(
    faculty_id: uuid.UUID,
    service: FacultyService = Depends(get_faculty_service),
) -> dict:
    faculty = await service.get_faculty(faculty_id)
    return success_response(
        data=FacultyResponse.model_validate(faculty),
        message="Faculty profile retrieved",
    )


@router.get("/{faculty_id}/workload", summary="Workload for one faculty member")
async def get_faculty_workload(
    faculty_id: uuid.UUID,
    service: FacultyService = Depends(get_faculty_service),
) -> dict:
    report = await service.get_workload_report(faculty_id=faculty_id)
    if not report:
        raise NotFoundException(f"Faculty not found or inactive: {faculty_id}")
    return success_response(
        data=report[0].model_dump(),
        message="Workload retrieved",
    )


@router.put("/{faculty_id}", summary="Update faculty profile")
async def update_faculty(
    faculty_id: uuid.UUID,
    payload: FacultyUpdate,
    service: FacultyService = Depends(get_faculty_service),
) -> dict:
    faculty = await service.update_faculty(faculty_id, payload)
    return success_response(
        data=FacultyResponse.model_validate(faculty),
        message="Faculty profile updated",
    )


@router.delete("/{faculty_id}", summary="Deactivate faculty")
async def deactivate_faculty(
    faculty_id: uuid.UUID,
    service: FacultyService = Depends(get_faculty_service),
) -> dict:
    await service.deactivate_faculty(faculty_id)
    return success_response(
        data={"faculty_id": str(faculty_id), "is_active": False},
        message="Faculty deactivated",
    )


