"""
app/routers/students.py
~~~~~~~~~~~~~~~~~~~~~~~
FastAPI CRUD router for the Student module.

Endpoint map
────────────
  POST   /students               Create a new student admission record
  GET    /students               Paginated, filterable student list
  GET    /students/{id}          Fetch one student by UUID
  PUT    /students/{id}          Full / partial update of a student record
  DELETE /students/{id}          Soft-delete (sets is_deleted = True)

  PATCH  /students/{id}/status   Lifecycle status transition (bonus endpoint —
                                 required for any real ERP workflow)

Architecture
────────────
Router  — HTTP layer only: path params, body parsing, status codes, response
          serialisation.  Zero raw SQL.  Zero business logic.

Service — ``StudentService`` class holds every database operation as an async
          method.  Injected into each route via FastAPI dependency injection.
          Keeps the routes short and the logic testable in isolation.

Each route is ~5–15 lines.  Every significant decision is documented inline.
"""

from __future__ import annotations

import logging
import uuid
from datetime import date
from typing import List, Optional, Sequence, Tuple

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy import Select, asc, desc, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    AlreadyExistsException,
    NotFoundException,
    ValidationException,
)
from app.core.responses import PaginationMeta, success_response
from app.database import get_db
from app.models.student import Student, StudentStatus
from app.schemas.student import (
    StudentCreate,
    StudentListResponse,
    StudentResponse,
    StudentSearchParams,
    StudentStatusUpdate,
    StudentUpdate,
)

logger = logging.getLogger(__name__)


# =============================================================================
# Admission-number and roll-number generators
# =============================================================================

async def _next_sequence(db: AsyncSession, key: str) -> int:
    """
    Atomically increment and return the next value for a named sequence.

    Uses ``SELECT ... FOR UPDATE`` on the ``sequences`` table (defined in
    schema.sql) so concurrent requests cannot generate the same number.
    Returns the *incremented* value (starts at 1 for a fresh sequence key).
    """
    from sqlalchemy import text

    # Lock the row for this sequence key; INSERT if it doesn't exist yet
    await db.execute(
        text(
            """
            INSERT INTO sequences (sequence_key, last_value)
            VALUES (:key, 0)
            ON CONFLICT (sequence_key) DO NOTHING
            """
        ),
        {"key": key},
    )
    result = await db.execute(
        text(
            """
            UPDATE sequences
               SET last_value = last_value + 1,
                   updated_at = NOW()
             WHERE sequence_key = :key
            RETURNING last_value
            """
        ),
        {"key": key},
    )
    row = result.fetchone()
    return row[0]  # type: ignore[index]


async def _generate_admission_number(
    db: AsyncSession, dept_code: str, year: int
) -> str:
    """
    Generate the next admission number in the format:
      ADM-{YEAR}-{DEPT_CODE}-{SEQ:03d}
      e.g.  ADM-2024-CS-001

    Sequence key is scoped to dept+year so each department restarts at 001
    each admission year.
    """
    seq_key = f"admission-{dept_code.upper()}-{year}"
    seq = await _next_sequence(db, seq_key)
    return f"ADM-{year}-{dept_code.upper()}-{seq:03d}"


# NEW — generates CO24001 (correct for your college)
async def _generate_roll_number(
    db: AsyncSession, dept_code: str, year: int
) -> str:
    seq_key = f"roll-CO-{str(year)[-2:]}"
    seq = await _next_sequence(db, seq_key)
    return f"CO{str(year)[-2:]}{seq:03d}"


async def _get_dept_code(db: AsyncSession, dept_id: uuid.UUID) -> str:
    """
    Fetch the dept_code for a given department UUID.
    Raises ``NotFoundException`` if the department does not exist.
    """
    from sqlalchemy import text

    result = await db.execute(
        text("SELECT dept_code FROM departments WHERE id = :id"),
        {"id": str(dept_id)},
    )
    row = result.fetchone()
    if not row:
        raise NotFoundException(
            f"Department not found: {dept_id}",
            detail={"dept_id": str(dept_id)},
        )
    return row[0]


# =============================================================================
# StudentService — all database operations
# =============================================================================

class StudentService:
    """
    Encapsulates every async database operation for the Student module.

    Instantiated once per request via the ``get_student_service`` dependency.
    The ``db`` session is injected by FastAPI and is already inside a
    request-scoped transaction (see ``app/database.py :: get_db``).
    """

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    # ─────────────────────────────────────────────────────────────────────────
    # CREATE
    # ─────────────────────────────────────────────────────────────────────────

    async def create(self, payload: StudentCreate) -> Student:
        """
        Persist a new student record.

        Steps
        ─────
        1. Verify email uniqueness (give a clear 409 instead of a raw DB error)
        2. Verify mobile uniqueness (same reason)
        3. Resolve the dept_code from dept_id (needed for number generation)
        4. Generate admission_number and roll_number atomically
        5. Build the ORM instance, flush to get the DB-assigned id, return it

        The ``db.flush()`` sends the INSERT to PostgreSQL inside the current
        transaction without committing.  The ``get_db`` dependency commits
        when the request handler returns successfully.
        """
        # ── 1. Email uniqueness ───────────────────────────────────────────────
        existing_email = await self.db.execute(
            select(Student.id).where(
                Student.email == payload.email,
                Student.is_deleted.is_(False),
            )
        )
        if existing_email.scalar_one_or_none() is not None:
            raise AlreadyExistsException(
                f"A student with email '{payload.email}' already exists",
                detail={"field": "email", "value": payload.email},
            )

        # ── 2. Mobile uniqueness ──────────────────────────────────────────────
        existing_mobile = await self.db.execute(
            select(Student.id).where(
                Student.mobile == payload.phone,
                Student.is_deleted.is_(False),
            )
        )
        if existing_mobile.scalar_one_or_none() is not None:
            raise AlreadyExistsException(
                f"A student with phone '{payload.phone}' already exists",
                detail={"field": "phone", "value": payload.phone},
            )

        # ── 3. Resolve dept_code ──────────────────────────────────────────────
        dept_code = await _get_dept_code(self.db, payload.department_id)

        # ── 4. Generate identifiers ───────────────────────────────────────────
        admission_number = await _generate_admission_number(
            self.db, dept_code, payload.admission_year
        )
        roll_number = await _generate_roll_number(
            self.db, dept_code, payload.admission_year
        )

        # ── 5. Build and flush the ORM instance ───────────────────────────────
        student = Student(
            # Generated identifiers
            admission_number=admission_number,
            roll_number=roll_number,
            reg_number=payload.reg_number,
            # Personal — full_name is the computed_field from StudentCreate
            full_name=payload.full_name,
            father_name=payload.father_name,
            mother_name=payload.mother_name,
            dob=payload.date_of_birth,
            gender=payload.gender,
            category=payload.category,
            blood_group=payload.blood_group,
            # Contact
            mobile=payload.phone,
            email=payload.email,
            alt_mobile=payload.alt_mobile,
            # Address
            address=payload.address,
            state=payload.state,
            district=payload.district,
            pincode=payload.pincode,
            # Academic
            dept_id=payload.department_id,
            course_id=payload.course_id,
            batch_id=payload.batch_id,
            current_sem_id=payload.current_sem_id,
            admission_year=payload.admission_year,
            # Defaults
            status=StudentStatus.ACTIVE,
            photo_path=payload.photo_path,
            is_deleted=False,
        )
        self.db.add(student)

        try:
            await self.db.flush()    # send INSERT; raises IntegrityError on race
        except IntegrityError as exc:
            await self.db.rollback()
            # Another request won the race on email/mobile unique constraint
            constraint = str(exc.orig).lower() if exc.orig else ""
            if "uq_student_email" in constraint:
                raise AlreadyExistsException(
                    "Email address is already registered",
                    detail={"field": "email"},
                ) from exc
            if "uq_roll_number" in constraint:
                raise AlreadyExistsException(
                    "Roll number collision — please retry",
                    detail={"field": "roll_number"},
                ) from exc
            raise AlreadyExistsException(
                "Student record conflicts with an existing entry",
                detail={"db_error": str(exc.orig)},
            ) from exc

        await self.db.refresh(student)
        logger.info(
            "Student created: id=%s admission=%s name=%r",
            student.id,
            student.admission_number,
            student.full_name,
        )
        return student

    # ─────────────────────────────────────────────────────────────────────────
    # LIST  (paginated, filtered, sorted)
    # ─────────────────────────────────────────────────────────────────────────

    async def list(
        self,
        params: StudentSearchParams,
    ) -> Tuple[Sequence[Student], int]:
        """
        Return a (rows, total_count) tuple for the given search parameters.

        Query strategy
        ──────────────
        - Base WHERE: ``is_deleted = FALSE`` always applied.
        - Free-text ``search``: OR across ``full_name``, ``admission_number``,
          ``roll_number`` using PostgreSQL ILIKE.  The GIN trigram index on
          ``full_name`` makes ILIKE fast for names; the other two columns are
          short and indexed by their unique constraints.
        - Each filter dimension adds an AND clause.
        - COUNT(*) is run as a separate query on the same WHERE so we get the
          total for pagination without fetching all rows.
        - ORDER BY is built from the validated ``order_by`` / ``order_dir``
          fields; the whitelist validator in the schema prevents injection.
        """
        base_where = [Student.is_deleted.is_(False)]

        # Free-text search across three identifier / name columns
        if params.search:
            term = f"%{params.search}%"
            base_where.append(
                or_(
                    Student.full_name.ilike(term),
                    Student.admission_number.ilike(term),
                    Student.roll_number.ilike(term),
                    Student.email.ilike(term),
                )
            )

        # Dimension filters
        if params.department_id:
            base_where.append(Student.dept_id == params.department_id)
        if params.batch_id:
            base_where.append(Student.batch_id == params.batch_id)
        if params.course_id:
            base_where.append(Student.course_id == params.course_id)
        if params.status:
            base_where.append(Student.status == params.status)
        if params.gender:
            base_where.append(Student.gender == params.gender)
        if params.category:
            base_where.append(Student.category == params.category)
        if params.admission_year:
            base_where.append(Student.admission_year == params.admission_year)

        # Total count for pagination metadata
        count_stmt = select(func.count()).select_from(Student).where(*base_where)
        total: int = (await self.db.execute(count_stmt)).scalar_one()

        # Determine sort column — whitelist validated in StudentSearchParams
        sort_col_map = {
            "full_name":        Student.full_name,
            "admission_number": Student.admission_number,
            "roll_number":      Student.roll_number,
            "email":            Student.email,
            "admission_year":   Student.admission_year,
            "created_at":       Student.created_at,
            "updated_at":       Student.updated_at,
            "status":           Student.status,
        }
        sort_col = sort_col_map.get(params.order_by, Student.created_at)
        sort_fn  = desc if params.order_dir == "desc" else asc

        # Fetch the requested page
        data_stmt: Select = (
            select(Student)
            .where(*base_where)
            .order_by(sort_fn(sort_col), asc(Student.id))  # id as tiebreaker
            .offset(params.offset)
            .limit(params.limit)
        )
        result = await self.db.execute(data_stmt)
        rows: Sequence[Student] = result.scalars().all()

        return rows, total

    # ─────────────────────────────────────────────────────────────────────────
    # GET ONE
    # ─────────────────────────────────────────────────────────────────────────

    async def get_by_id(self, student_id: uuid.UUID) -> Student:
        """
        Fetch a single non-deleted student by primary key.
        Raises ``NotFoundException`` (→ 404) if absent or soft-deleted.

        Uses ``db.get()`` which hits the SQLAlchemy identity map (session cache)
        first, then issues a SELECT by PK only if the object isn't cached.
        The subsequent is_deleted check filters out soft-deleted rows.
        """
        student: Optional[Student] = await self.db.get(Student, student_id)

        if student is None or student.is_deleted:
            raise NotFoundException(
                f"Student not found: {student_id}",
                detail={"student_id": str(student_id)},
            )
        return student

    # ─────────────────────────────────────────────────────────────────────────
    # UPDATE
    # ─────────────────────────────────────────────────────────────────────────

    async def update(
        self, student_id: uuid.UUID, payload: StudentUpdate
    ) -> Student:
        """
        Apply a partial or full update to a student record.

        Only fields present in the payload (non-None) are written; all others
        are left as-is.  This makes PUT behave as a PATCH for UX convenience
        while keeping the API contract as PUT.

        Name update — ``to_full_name()`` returns the joined string only when
        both ``first_name`` and ``last_name`` are present; the schema validator
        already guaranteed they are always paired.

        Uniqueness — re-check email and mobile only when they are changing to
        avoid false conflicts when the client sends the same value back.
        """
        student = await self.get_by_id(student_id)

        # ── Email uniqueness (only if changing) ───────────────────────────────
        if payload.email and payload.email != student.email:
            clash = await self.db.execute(
                select(Student.id).where(
                    Student.email == payload.email,
                    Student.is_deleted.is_(False),
                    Student.id != student_id,
                )
            )
            if clash.scalar_one_or_none() is not None:
                raise AlreadyExistsException(
                    f"Email '{payload.email}' is already registered to another student",
                    detail={"field": "email", "value": payload.email},
                )

        # ── Mobile uniqueness (only if changing) ──────────────────────────────
        if payload.phone and payload.phone != student.mobile:
            clash = await self.db.execute(
                select(Student.id).where(
                    Student.mobile == payload.phone,
                    Student.is_deleted.is_(False),
                    Student.id != student_id,
                )
            )
            if clash.scalar_one_or_none() is not None:
                raise AlreadyExistsException(
                    f"Phone '{payload.phone}' is already registered to another student",
                    detail={"field": "phone", "value": payload.phone},
                )

        # ── Apply non-None fields ─────────────────────────────────────────────
        # full_name — only update if both name parts were supplied
        new_full_name = payload.to_full_name()
        if new_full_name is not None:
            student.full_name = new_full_name

        # Mapping: schema field name → ORM column name
        field_to_col = {
            "father_name":    "father_name",
            "mother_name":    "mother_name",
            "date_of_birth":  "dob",           # schema alias → ORM column
            "gender":         "gender",
            "category":       "category",
            "blood_group":    "blood_group",
            "email":          "email",
            "phone":          "mobile",         # schema name → ORM column
            "alt_mobile":     "alt_mobile",
            "address":        "address",
            "state":          "state",
            "district":       "district",
            "pincode":        "pincode",
            "department_id":  "dept_id",        # schema name → ORM column
            "course_id":      "course_id",
            "batch_id":       "batch_id",
            "current_sem_id": "current_sem_id",
            "admission_year": "admission_year",
            "reg_number":     "reg_number",
            "photo_path":     "photo_path",
        }

        for schema_field, orm_col in field_to_col.items():
            value = getattr(payload, schema_field, None)
            if value is not None:
                setattr(student, orm_col, value)

        try:
            await self.db.flush()
        except IntegrityError as exc:
            await self.db.rollback()
            constraint = str(exc.orig).lower() if exc.orig else ""
            if "uq_student_email" in constraint:
                raise AlreadyExistsException(
                    "Email address is already registered",
                    detail={"field": "email"},
                ) from exc
            raise ValidationException(
                "Update violates a database constraint",
                detail={"db_error": str(exc.orig)},
            ) from exc

        await self.db.refresh(student)
        logger.info("Student updated: id=%s", student_id)
        return student

    # ─────────────────────────────────────────────────────────────────────────
    # STATUS TRANSITION
    # ─────────────────────────────────────────────────────────────────────────

    # Valid state-machine transitions:
    _VALID_TRANSITIONS: dict[StudentStatus, set[StudentStatus]] = {
        StudentStatus.ACTIVE:    {StudentStatus.SUSPENDED, StudentStatus.DETAINED,
                                  StudentStatus.PASSOUT, StudentStatus.CANCELLED},
        StudentStatus.SUSPENDED: {StudentStatus.ACTIVE, StudentStatus.CANCELLED},
        StudentStatus.DETAINED:  {StudentStatus.ACTIVE},
        StudentStatus.PASSOUT:   {StudentStatus.ALUMNI},
        StudentStatus.ALUMNI:    set(),
        StudentStatus.CANCELLED: set(),
    }

    async def update_status(
        self, student_id: uuid.UUID, payload: StudentStatusUpdate
    ) -> Student:
        """
        Transition a student to a new lifecycle status.

        Enforces the state-machine defined in ``_VALID_TRANSITIONS``.
        Raises ``ValidationException`` (→ 422) for illegal transitions so
        the caller receives a clear message rather than a silent no-op.
        """
        student = await self.get_by_id(student_id)

        current = StudentStatus(student.status) \
            if isinstance(student.status, str) else student.status

        target_str = payload.status if isinstance(payload.status, str) \
            else payload.status.value
        target = StudentStatus(target_str)

        allowed = self._VALID_TRANSITIONS.get(current, set())
        if target not in allowed:
            raise ValidationException(
                f"Cannot transition from '{current.value}' to '{target.value}'",
                detail={
                    "current_status": current.value,
                    "requested_status": target.value,
                    "allowed_transitions": [s.value for s in allowed],
                },
            )

        student.status = target
        await self.db.flush()
        await self.db.refresh(student)

        logger.info(
            "Student status changed: id=%s  %s → %s  reason=%r",
            student_id,
            current.value,
            target.value,
            payload.reason,
        )
        return student

    # ─────────────────────────────────────────────────────────────────────────
    # SOFT DELETE
    # ─────────────────────────────────────────────────────────────────────────

    async def soft_delete(self, student_id: uuid.UUID) -> None:
        """
        Soft-delete a student by setting ``is_deleted = True``.

        The row is NOT removed from the database so that:
        - Foreign-key references from fee_ledger, attendance_records, etc.
          remain intact.
        - The record can be inspected or restored by a superadmin.
        - The audit log retains full history.

        A student cannot be deleted if their status is PASSOUT or ALUMNI —
        those records are permanent and must be handled through the alumni
        module's archival workflow.
        """
        student = await self.get_by_id(student_id)

        current = StudentStatus(student.status) \
            if isinstance(student.status, str) else student.status

        if current in (StudentStatus.PASSOUT, StudentStatus.ALUMNI):
            raise ValidationException(
                f"Cannot delete a student with status '{current.value}'. "
                "Use the Alumni module to archive this record.",
                detail={"status": current.value},
            )

        student.is_deleted = True
        await self.db.flush()
        logger.info("Student soft-deleted: id=%s", student_id)


# =============================================================================
# Dependency — inject service into routes
# =============================================================================

async def get_student_service(
    db: AsyncSession = Depends(get_db),
) -> StudentService:
    """
    FastAPI dependency that constructs a ``StudentService`` bound to the
    current request's database session.

    Usage in a route:
        service: StudentService = Depends(get_student_service)
    """
    return StudentService(db)


# =============================================================================
# Router
# =============================================================================

router = APIRouter(
    prefix="/students",
    tags=["Students"],
    responses={
        404: {"description": "Student not found"},
        422: {"description": "Validation error"},
        409: {"description": "Conflict — duplicate email or phone"},
    },
)


# =============================================================================
# POST /students — Create
# =============================================================================

@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="Create a new student admission record",
    response_description="The newly created student with generated admission and roll numbers",
)
async def create_student(
    payload: StudentCreate,
    service: StudentService = Depends(get_student_service),
) -> dict:
    """
    Register a new student and generate their admission number and roll number.

    **Generated automatically:**
    - `admission_number` — format `ADM-{YEAR}-{DEPT}-{SEQ}`
    - `roll_number`      — format `{DEPT}{YY}{SEQ}`

    **Uniqueness enforced:**
    - `email` — must be unique across all active students
    - `phone` — must be unique across all active students
    """
    student = await service.create(payload)
    return success_response(
        data=StudentResponse.model_validate(student),
        message="Student created successfully",
    )


# =============================================================================
# GET /students — List
# =============================================================================

@router.get(
    "",
    status_code=status.HTTP_200_OK,
    summary="List students with filters and pagination",
    response_description="Paginated list of student summaries",
)
async def list_students(
    # FastAPI reads each StudentSearchParams field as a separate query param
    # because the class has no body fields — Depends() is used instead of
    # a request body.
    params: StudentSearchParams = Depends(),
    service: StudentService = Depends(get_student_service),
) -> dict:
    """
    Return a paginated, filterable list of students.

    **Filter parameters** (all optional):
    - `search`         — free-text search across name, admission number, roll number, email
    - `department_id`  — filter by department UUID
    - `batch_id`       — filter by batch UUID
    - `course_id`      — filter by course UUID
    - `status`         — one of: active, suspended, detained, passout, alumni, cancelled
    - `gender`         — male / female / other
    - `category`       — general / obc / sc / st / ews / other
    - `admission_year` — e.g. 2024

    **Pagination:**
    - `page`  — 1-based page number (default: 1)
    - `limit` — rows per page, max 200 (default: 20)

    **Sorting:**
    - `order_by`  — column name (default: created_at)
    - `order_dir` — asc / desc (default: desc)
    """
    rows, total = await service.list(params)

    return success_response(
        data=[StudentListResponse.model_validate(s) for s in rows],
        message=f"{total} student(s) found",
        pagination=PaginationMeta.build(
            page=params.page,
            limit=params.limit,
            total=total,
        ),
    )


# =============================================================================
# GET /students/{id} — Retrieve one
# =============================================================================

@router.get(
    "/{student_id}",
    status_code=status.HTTP_200_OK,
    summary="Retrieve a student's full profile",
    response_description="Complete student record including computed age and is_active flag",
)
async def get_student(
    student_id: uuid.UUID = Path(
        ...,
        description="UUID of the student to retrieve",
        examples=["h1000000-0000-0000-0000-000000000001"],
    ),
    service: StudentService = Depends(get_student_service),
) -> dict:
    """
    Fetch a single student's full profile by their UUID primary key.

    Returns `404` if the student does not exist or has been soft-deleted.
    """
    student = await service.get_by_id(student_id)
    return success_response(
        data=StudentResponse.model_validate(student),
        message="Student retrieved successfully",
    )


# =============================================================================
# PUT /students/{id} — Update
# =============================================================================

@router.put(
    "/{student_id}",
    status_code=status.HTTP_200_OK,
    summary="Update a student record",
    response_description="The updated student record",
)
async def update_student(
    student_id: uuid.UUID = Path(
        ...,
        description="UUID of the student to update",
    ),
    payload: StudentUpdate = ...,
    service: StudentService = Depends(get_student_service),
) -> dict:
    """
    Update one or more fields on an existing student record.

    **Partial update supported:** send only the fields you want to change.
    Fields omitted from the request body are left unchanged.

    **Name updates require both parts:** if you send `first_name`, you must
    also send `last_name` (and vice versa) so the full name remains complete.

    **Status changes** are NOT handled here — use
    `PATCH /students/{id}/status` for lifecycle transitions.

    **Immutable fields** (ignored even if sent):
    - `id`, `admission_number`, `roll_number`, `created_at`
    """
    student = await service.update(student_id, payload)
    return success_response(
        data=StudentResponse.model_validate(student),
        message="Student updated successfully",
    )


# =============================================================================
# DELETE /students/{id} — Soft delete
# =============================================================================

@router.delete(
    "/{student_id}",
    status_code=status.HTTP_200_OK,
    summary="Soft-delete a student record",
    response_description="Confirmation that the record has been deactivated",
)
async def delete_student(
    student_id: uuid.UUID = Path(
        ...,
        description="UUID of the student to delete",
    ),
    service: StudentService = Depends(get_student_service),
) -> dict:
    """
    Soft-delete a student by setting `is_deleted = true`.

    The database row is **not removed**.  All linked records (fee ledger,
    attendance, documents) remain intact for audit and compliance purposes.

    **Cannot delete** students whose status is `passout` or `alumni` —
    those must be handled through the Alumni module.

    Returns `404` if the student does not exist or is already deleted.
    """
    await service.soft_delete(student_id)
    return success_response(
        data={"student_id": str(student_id), "is_deleted": True},
        message="Student record deactivated successfully",
    )


# =============================================================================
# PATCH /students/{id}/status — Status transition
# =============================================================================

@router.patch(
    "/{student_id}/status",
    status_code=status.HTTP_200_OK,
    summary="Change a student's lifecycle status",
    response_description="The student record with the updated status",
)
async def update_student_status(
    student_id: uuid.UUID = Path(
        ...,
        description="UUID of the student whose status should change",
    ),
    payload: StudentStatusUpdate = ...,
    service: StudentService = Depends(get_student_service),
) -> dict:
    """
    Transition a student to a new lifecycle status.

    **Valid transitions:**

    | From       | Allowed targets                            |
    |------------|--------------------------------------------|
    | active     | suspended, detained, passout, cancelled    |
    | suspended  | active, cancelled                          |
    | detained   | active                                     |
    | passout    | alumni                                     |
    | alumni     | *(terminal — no transitions)*              |
    | cancelled  | *(terminal — no transitions)*              |

    A `reason` string is **required** for suspension, detention, and
    cancellation so the audit trail is always meaningful.
    """
    student = await service.update_status(student_id, payload)
    return success_response(
        data=StudentResponse.model_validate(student),
        message=f"Student status changed to '{payload.status}'",
    )