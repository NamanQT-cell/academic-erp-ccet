"""
app/routers/alumni.py
~~~~~~~~~~~~~~~~~~~~~
FastAPI router for the Alumni & Passout Workflow module.

Endpoint map
────────────
  Passout
    GET    /alumni/passout/eligibility/{student_id}   Check eligibility
    POST   /alumni/passout/process                    Process one student
    POST   /alumni/passout/process-batch               Process entire batch
    GET    /alumni/passout/{student_id}                Get passout record

  Alumni Directory
    GET    /alumni                                     Directory (filterable)
    GET    /alumni/{id}                                 Full alumni profile
    PUT    /alumni/{id}                                 Update alumni profile
    GET    /alumni/stats                                Dashboard statistics

Workflow
────────
  Active Student
       │
       ▼  eligibility check (no dues, all docs verified)
  Passout Processing
       │
       ▼  creates passout_records row
       │  generates degree + migration certificate paths
       ▼
  Student.status → 'passout' → 'alumni'
       │
       ▼  creates alumni row
  Alumni Database
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional, Sequence

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AlreadyExistsException, NotFoundException, ValidationException
from app.core.responses import PaginationMeta, success_response
from app.database import get_db
from app.models.alumni import Alumni, PassoutRecord
from app.models.student import Student, StudentStatus
from app.schemas.alumni import (
    AlumniDirectoryEntry,
    AlumniResponse,
    AlumniSearchParams,
    AlumniStatsResponse,
    AlumniUpdate,
    BatchPassoutRequest,
    BatchPassoutResult,
    PassoutEligibilityCheck,
    PassoutProcessRequest,
    PassoutRecordResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/alumni", tags=["Alumni & Passout"])

MIN_SEMESTERS_FOR_PASSOUT = 8   # standard 4-year B.Tech


# =============================================================================
# AlumniService
# =============================================================================

class AlumniService:

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    # ── Eligibility ───────────────────────────────────────────────────────────

    async def check_eligibility(self, student_id: uuid.UUID) -> PassoutEligibilityCheck:
        student = await self.db.get(Student, student_id)
        if not student or student.is_deleted:
            raise NotFoundException(f"Student not found: {student_id}")

        reasons: List[str] = []

        # 1. Status must be active
        current_status = StudentStatus(student.status) if isinstance(student.status, str) else student.status
        if current_status != StudentStatus.ACTIVE:
            reasons.append(f"Student status is '{current_status.value}', must be 'active'")

        # 2. No pending fee dues
        dues_result = await self.db.execute(
            text("""
                SELECT COALESCE(SUM(amount_due + fine_amount - amount_paid - waived_amount), 0)
                FROM fee_ledger
                WHERE student_id = :student_id
                  AND status IN ('unpaid', 'partial', 'overdue')
            """),
            {"student_id": str(student_id)},
        )
        pending_balance = dues_result.scalar_one() or Decimal("0.00")
        if pending_balance > 0:
            reasons.append(f"Pending fee dues: ₹{pending_balance}")

        # 3. Minimum semesters completed
        sem_result = await self.db.execute(
            text("""
                SELECT COUNT(DISTINCT semester_id)
                FROM marks
                WHERE student_id = :student_id AND is_declared = TRUE
            """),
            {"student_id": str(student_id)},
        )
        semesters_completed = sem_result.scalar_one() or 0
        if semesters_completed < MIN_SEMESTERS_FOR_PASSOUT:
            reasons.append(
                f"Only {semesters_completed} of {MIN_SEMESTERS_FOR_PASSOUT} "
                f"semesters completed with declared results"
            )

        # 4. Not already processed
        existing = await self.db.execute(
            select(PassoutRecord.id).where(PassoutRecord.student_id == student_id)
        )
        if existing.scalar_one_or_none():
            reasons.append("Passout already processed for this student")

        return PassoutEligibilityCheck(
            student_id=student_id,
            is_eligible=len(reasons) == 0,
            blocking_reasons=reasons,
            pending_fee_balance=pending_balance,
            current_status=current_status.value,
            semesters_completed=semesters_completed,
            semesters_required=MIN_SEMESTERS_FOR_PASSOUT,
        )

    # ── Process single passout ───────────────────────────────────────────────

    async def process_passout(
        self, payload: PassoutProcessRequest
    ) -> PassoutRecord:
        eligibility = await self.check_eligibility(payload.student_id)
        if not eligibility.is_eligible:
            raise ValidationException(
                "Student is not eligible for passout",
                detail={"blocking_reasons": eligibility.blocking_reasons},
            )

        student = await self.db.get(Student, payload.student_id)

        # Generate certificate numbers
        degree_cert_number = await self._generate_cert_number(
            "degree", student.dept_id, payload.passout_year
        )
        migration_cert_number = await self._generate_cert_number(
            "migration", student.dept_id, payload.passout_year
        )

        passout_record = PassoutRecord(
            student_id=payload.student_id,
            batch_id=student.batch_id,
            graduation_year=payload.graduation_year,
            passout_year=payload.passout_year,
            final_cgpa=payload.final_cgpa,
            total_backlogs=payload.total_backlogs,
            degree_cert_number=degree_cert_number,
            migration_cert_number=migration_cert_number,
            processed_by=payload.processed_by,
            remarks=payload.remarks,
        )

        if payload.generate_certificates:
            # Certificate PDF generation is handled by a Celery task in
            # production. Here we set the expected path; the PDF module
            # (Phase 3) will write the actual file and update this path.
            passout_record.degree_cert_path = (
                f"certificates/degree/{payload.student_id}.pdf"
            )
            passout_record.migration_cert_path = (
                f"certificates/migration/{payload.student_id}.pdf"
            )
            passout_record.cert_generated_at = datetime.now(timezone.utc)

        self.db.add(passout_record)
        await self.db.flush()

        # Transition student status: active → passout
        student.status = StudentStatus.PASSOUT
        await self.db.flush()

        # Create alumni record automatically
        alumni = Alumni(
            student_id=payload.student_id,
            passout_record_id=passout_record.id,
            employment_status="unknown",
            current_mobile=student.mobile,
            current_email=student.email,
        )
        self.db.add(alumni)
        await self.db.flush()

        # Final transition: passout → alumni
        student.status = StudentStatus.ALUMNI
        await self.db.flush()
        await self.db.refresh(passout_record)

        logger.info(
            "Passout processed: student=%s year=%s cgpa=%s",
            payload.student_id, payload.passout_year, payload.final_cgpa,
        )
        return passout_record

    async def _generate_cert_number(
        self, cert_type: str, dept_id: uuid.UUID, year: int
    ) -> str:
        dept_result = await self.db.execute(
            text("SELECT dept_code FROM departments WHERE id = :id"),
            {"id": str(dept_id)},
        )
        dept_code = dept_result.scalar_one()

        seq_key = f"{cert_type}-{dept_code}-{year}"
        await self.db.execute(
            text(
                "INSERT INTO sequences (sequence_key, last_value) "
                "VALUES (:key, 0) ON CONFLICT (sequence_key) DO NOTHING"
            ),
            {"key": seq_key},
        )
        result = await self.db.execute(
            text(
                "UPDATE sequences SET last_value = last_value + 1, "
                "updated_at = NOW() WHERE sequence_key = :key RETURNING last_value"
            ),
            {"key": seq_key},
        )
        seq = result.fetchone()[0]
        prefix = "DEG" if cert_type == "degree" else "MIG"
        return f"{prefix}/{dept_code}/{year}/{seq:03d}"

    # ── Batch passout ─────────────────────────────────────────────────────────

    async def process_batch(
        self, payload: BatchPassoutRequest
    ) -> BatchPassoutResult:
        students_result = await self.db.execute(
            select(Student).where(
                Student.batch_id == payload.batch_id,
                Student.status   == StudentStatus.ACTIVE,
                Student.is_deleted.is_(False),
            )
        )
        students = students_result.scalars().all()

        if not students:
            raise ValidationException(
                "No active students found in this batch",
                detail={"batch_id": str(payload.batch_id)},
            )

        processed = 0
        skipped = 0
        skipped_details: List[dict] = []

        for student in students:
            eligibility = await self.check_eligibility(student.id)
            if not eligibility.is_eligible:
                if payload.skip_ineligible:
                    skipped += 1
                    skipped_details.append({
                        "student_id": str(student.id),
                        "admission_number": student.admission_number,
                        "full_name": student.full_name,
                        "reasons": eligibility.blocking_reasons,
                    })
                    continue
                else:
                    raise ValidationException(
                        f"Student {student.admission_number} is not eligible",
                        detail={"reasons": eligibility.blocking_reasons},
                    )

            single_request = PassoutProcessRequest(
                student_id=student.id,
                graduation_year=payload.graduation_year,
                passout_year=payload.passout_year,
                processed_by=payload.processed_by,
                generate_certificates=payload.generate_certificates,
            )
            await self.process_passout(single_request)
            processed += 1

        logger.info(
            "Batch passout: batch=%s processed=%d skipped=%d",
            payload.batch_id, processed, skipped,
        )
        return BatchPassoutResult(
            batch_id=payload.batch_id,
            total_students=len(students),
            processed=processed,
            skipped=skipped,
            skipped_details=skipped_details,
        )

    # ── Get passout record ───────────────────────────────────────────────────

    async def get_passout_record(self, student_id: uuid.UUID) -> PassoutRecord:
        result = await self.db.execute(
            select(PassoutRecord).where(PassoutRecord.student_id == student_id)
        )
        record = result.scalar_one_or_none()
        if not record:
            raise NotFoundException(
                f"No passout record found for student: {student_id}"
            )
        return record

    # ── Alumni directory ──────────────────────────────────────────────────────

    async def list_alumni(
        self, params: AlumniSearchParams
    ) -> tuple[list, int]:
        conditions = ["1=1"]
        sql_params: dict = {}

        if params.search:
            conditions.append(
                "(s.full_name ILIKE :search OR s.admission_number ILIKE :search)"
            )
            sql_params["search"] = f"%{params.search}%"
        if params.dept_id:
            conditions.append("s.dept_id = :dept_id")
            sql_params["dept_id"] = str(params.dept_id)
        if params.course_id:
            conditions.append("s.course_id = :course_id")
            sql_params["course_id"] = str(params.course_id)
        if params.passout_year:
            conditions.append("pr.passout_year = :passout_year")
            sql_params["passout_year"] = params.passout_year
        if params.employment_status:
            conditions.append("a.employment_status = :employment_status")
            sql_params["employment_status"] = params.employment_status
        if params.company_name:
            conditions.append("a.company_name ILIKE :company_name")
            sql_params["company_name"] = f"%{params.company_name}%"
        if params.current_city:
            conditions.append("a.current_city ILIKE :current_city")
            sql_params["current_city"] = f"%{params.current_city}%"

        where = " AND ".join(conditions)

        count_result = await self.db.execute(
            text(f"""
                SELECT COUNT(*)
                FROM alumni a
                JOIN students s          ON s.id = a.student_id
                JOIN passout_records pr  ON pr.id = a.passout_record_id
                WHERE {where}
            """),
            sql_params,
        )
        total = count_result.scalar_one()

        sql_params["limit"]  = params.limit
        sql_params["offset"] = params.offset

        data_result = await self.db.execute(
            text(f"""
                SELECT
                    a.id, a.student_id, s.full_name, s.admission_number,
                    d.dept_name, c.course_name, b.batch_name,
                    pr.passout_year,
                    a.employment_status, a.company_name, a.designation,
                    a.current_city, a.is_contactable
                FROM alumni a
                JOIN students s          ON s.id = a.student_id
                JOIN departments d        ON d.id = s.dept_id
                JOIN courses c            ON c.id = s.course_id
                JOIN batches b            ON b.id = s.batch_id
                JOIN passout_records pr   ON pr.id = a.passout_record_id
                WHERE {where}
                ORDER BY pr.passout_year DESC, s.full_name
                LIMIT :limit OFFSET :offset
            """),
            sql_params,
        )
        rows = [dict(r._mapping) for r in data_result.fetchall()]
        return rows, total

    async def get_alumni_profile(self, alumni_id: uuid.UUID) -> Alumni:
        alumnus = await self.db.get(Alumni, alumni_id)
        if not alumnus:
            raise NotFoundException(f"Alumni profile not found: {alumni_id}")
        return alumnus

    async def update_alumni(
        self, alumni_id: uuid.UUID, payload: AlumniUpdate
    ) -> Alumni:
        alumnus = await self.get_alumni_profile(alumni_id)

        for field in payload.model_fields:
            value = getattr(payload, field)
            if value is not None:
                setattr(alumnus, field, value)

        alumnus.profile_updated_at = datetime.now(timezone.utc)
        await self.db.flush()
        await self.db.refresh(alumnus)
        logger.info("Alumni profile updated: id=%s", alumni_id)
        return alumnus

    # ── Statistics ────────────────────────────────────────────────────────────

    async def get_stats(self) -> AlumniStatsResponse:
        status_result = await self.db.execute(
            text("""
                SELECT
                    COUNT(*) AS total,
                    COUNT(*) FILTER (WHERE employment_status = 'employed')        AS employed,
                    COUNT(*) FILTER (WHERE employment_status = 'higher_studies')  AS higher_studies,
                    COUNT(*) FILTER (WHERE employment_status = 'self_employed')   AS self_employed,
                    COUNT(*) FILTER (WHERE employment_status = 'unemployed')      AS unemployed,
                    COUNT(*) FILTER (WHERE employment_status = 'unknown' OR employment_status IS NULL)
                                                                                   AS unknown_status,
                    AVG(package_lpa) FILTER (WHERE package_lpa IS NOT NULL)       AS avg_package
                FROM alumni
            """)
        )
        row = status_result.fetchone()

        companies_result = await self.db.execute(
            text("""
                SELECT company_name, COUNT(*) AS count
                FROM alumni
                WHERE company_name IS NOT NULL
                GROUP BY company_name
                ORDER BY count DESC
                LIMIT 10
            """)
        )
        top_companies = [dict(r._mapping) for r in companies_result.fetchall()]

        year_result = await self.db.execute(
            text("""
                SELECT pr.passout_year, COUNT(*) AS count
                FROM alumni a
                JOIN passout_records pr ON pr.id = a.passout_record_id
                GROUP BY pr.passout_year
                ORDER BY pr.passout_year DESC
                LIMIT 10
            """)
        )
        by_year = [dict(r._mapping) for r in year_result.fetchall()]

        return AlumniStatsResponse(
            total_alumni=row.total,
            employed_count=row.employed,
            higher_studies_count=row.higher_studies,
            self_employed_count=row.self_employed,
            unemployed_count=row.unemployed,
            unknown_count=row.unknown_status,
            avg_package_lpa=float(row.avg_package) if row.avg_package else None,
            top_companies=top_companies,
            by_passout_year=by_year,
        )


# =============================================================================
# Dependency
# =============================================================================

async def get_alumni_service(db: AsyncSession = Depends(get_db)) -> AlumniService:
    return AlumniService(db)


# =============================================================================
# Routes — Passout
# =============================================================================

@router.get(
    "/passout/eligibility/{student_id}",
    summary="Check passout eligibility for a student",
)
async def check_eligibility(
    student_id: uuid.UUID,
    service: AlumniService = Depends(get_alumni_service),
) -> dict:
    """
    Checks whether a student can be passed out.

    **Eligibility requires:**
    - Student status is 'active'
    - No pending fee dues
    - At least 8 semesters with declared results
    - Not already processed for passout
    """
    result = await service.check_eligibility(student_id)
    return success_response(
        data=result.model_dump(),
        message="Eligible for passout" if result.is_eligible else "Not eligible for passout",
    )


@router.post(
    "/passout/process",
    status_code=status.HTTP_201_CREATED,
    summary="Process passout for a single student",
)
async def process_passout(
    payload: PassoutProcessRequest,
    service: AlumniService = Depends(get_alumni_service),
) -> dict:
    """
    Process the full passout workflow for one student:

    1. Verify eligibility
    2. Create passout record with CGPA and certificate numbers
    3. Generate degree and migration certificate paths
    4. Transition student status: active → passout → alumni
    5. Create alumni directory entry automatically
    """
    record = await service.process_passout(payload)
    return success_response(
        data=PassoutRecordResponse.model_validate(record),
        message="Student passout processed successfully",
    )


@router.post(
    "/passout/process-batch",
    status_code=status.HTTP_201_CREATED,
    summary="Process passout for an entire batch",
)
async def process_batch_passout(
    payload: BatchPassoutRequest,
    service: AlumniService = Depends(get_alumni_service),
) -> dict:
    """
    Process passout for all active, eligible students in a batch.

    By default, ineligible students are skipped (not failed) and listed
    in the response with their blocking reasons. Set `skip_ineligible=false`
    to fail the entire batch if any student is ineligible.
    """
    result = await service.process_batch(payload)
    return success_response(
        data=result.model_dump(),
        message=f"Batch passout complete — {result.processed} processed, "
                f"{result.skipped} skipped",
    )


@router.get("/passout/{student_id}", summary="Get a student's passout record")
async def get_passout_record(
    student_id: uuid.UUID,
    service: AlumniService = Depends(get_alumni_service),
) -> dict:
    record = await service.get_passout_record(student_id)
    return success_response(
        data=PassoutRecordResponse.model_validate(record),
        message="Passout record retrieved",
    )


# =============================================================================
# Routes — Alumni Directory
# =============================================================================

@router.get("", summary="Alumni directory (filterable, paginated)")
async def list_alumni(
    params: AlumniSearchParams = Depends(),
    service: AlumniService = Depends(get_alumni_service),
) -> dict:
    """
    Search and filter the alumni directory.

    **Filters:** search (name/admission number), dept_id, course_id,
    passout_year, employment_status, company_name, current_city
    """
    rows, total = await service.list_alumni(params)
    return success_response(
        data=rows,
        message=f"{total} alumni found",
        pagination=PaginationMeta.build(page=params.page, limit=params.limit, total=total),
    )


@router.get("/stats", summary="Alumni statistics for dashboard")
async def get_alumni_stats(
    service: AlumniService = Depends(get_alumni_service),
) -> dict:
    """Returns aggregated alumni statistics: employment breakdown, top companies, by year."""
    stats = await service.get_stats()
    return success_response(
        data=stats.model_dump(),
        message="Alumni statistics retrieved",
    )


@router.get("/{alumni_id}", summary="Get full alumni profile")
async def get_alumni_profile(
    alumni_id: uuid.UUID,
    service: AlumniService = Depends(get_alumni_service),
) -> dict:
    alumnus = await service.get_alumni_profile(alumni_id)
    return success_response(
        data=AlumniResponse.model_validate(alumnus),
        message="Alumni profile retrieved",
    )


@router.put("/{alumni_id}", summary="Update alumni profile")
async def update_alumni(
    alumni_id: uuid.UUID,
    payload: AlumniUpdate,
    service: AlumniService = Depends(get_alumni_service),
) -> dict:
    """
    Update an alumnus's employment status, company, or contact details.
    Used both by alumni self-service updates and admin edits.
    """
    alumnus = await service.update_alumni(alumni_id, payload)
    return success_response(
        data=AlumniResponse.model_validate(alumnus),
        message="Alumni profile updated successfully",
    )