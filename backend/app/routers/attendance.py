"""
app/routers/attendance.py
~~~~~~~~~~~~~~~~~~~~~~~~~
FastAPI router for the Attendance module.

Endpoint map
────────────
  POST   /attendance/bulk                    Mark attendance for entire class
  POST   /attendance/single                  Mark attendance for one student
  PUT    /attendance/{id}/correct            Correct a marked entry
  GET    /attendance/student/{student_id}    Student attendance by semester
  GET    /attendance/report/absentees        Absentees for a specific date
  GET    /attendance/report/defaulters       Students below attendance threshold
  GET    /attendance/report/monthly          Monthly subject-wise report
  POST   /attendance/upload/csv             Upload CSV (sync processing)
  GET    /attendance/upload/{task_id}        CSV upload status
"""

from __future__ import annotations

import csv
import io
import logging
import uuid
from datetime import date, datetime, timezone
from typing import List, Optional, Sequence

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from sqlalchemy import and_, func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundException, ValidationException
from app.core.responses import PaginationMeta, success_response
from app.database import get_db
from app.models.attendance import AttendanceImport, AttendanceRecord, AttendanceStatus, ImportTaskStatus
from app.models.student import Student
from app.schemas.attendance import (
    AbsenteeEntry,
    AbsenteeReport,
    AttendanceBulkCreate,
    AttendanceCorrectionRequest,
    AttendanceRecordResponse,
    AttendanceSingleCreate,
    BulkAttendanceResult,
    CSVUploadResponse,
    DefaulterEntry,
    ImportStatusResponse,
    StudentAttendanceReport,
    SubjectAttendanceSummary,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/attendance", tags=["Attendance"])

DEFAULT_THRESHOLD = 75.0   # defaulter threshold percentage


# =============================================================================
# AttendanceService
# =============================================================================

class AttendanceService:

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    # ── Mark bulk ─────────────────────────────────────────────────────────────

    async def mark_bulk(
        self, payload: AttendanceBulkCreate
    ) -> BulkAttendanceResult:
        """
        Mark attendance for all students in a class session.
        Uses INSERT ... ON CONFLICT DO UPDATE (upsert) so re-submitting
        the same date updates existing records rather than erroring.
        """
        inserted = 0
        updated  = 0
        errors: list = []

        for entry in payload.records:
            try:
                # Try insert first
                record = AttendanceRecord(
                    student_id=entry.student_id,
                    semester_id=payload.semester_id,
                    subject_id=payload.subject_id,
                    marked_by=payload.marked_by,
                    attendance_date=payload.attendance_date,
                    status=entry.status,
                )
                self.db.add(record)
                await self.db.flush()
                inserted += 1

            except IntegrityError:
                await self.db.rollback()
                # Record exists — update it
                try:
                    existing_result = await self.db.execute(
                        select(AttendanceRecord).where(
                            AttendanceRecord.student_id      == entry.student_id,
                            AttendanceRecord.subject_id      == payload.subject_id,
                            AttendanceRecord.attendance_date == payload.attendance_date,
                        )
                    )
                    existing = existing_result.scalar_one_or_none()
                    if existing:
                        existing.status    = entry.status
                        existing.marked_by = payload.marked_by
                        await self.db.flush()
                        updated += 1
                except Exception as exc:
                    errors.append({
                        "student_id": str(entry.student_id),
                        "error": str(exc),
                    })

            except Exception as exc:
                await self.db.rollback()
                errors.append({
                    "student_id": str(entry.student_id),
                    "error": str(exc),
                })

        logger.info(
            "Bulk attendance: date=%s subject=%s inserted=%d updated=%d errors=%d",
            payload.attendance_date, payload.subject_id,
            inserted, updated, len(errors),
        )

        return BulkAttendanceResult(
            inserted=inserted,
            updated=updated,
            skipped=0,
            errors=errors,
            date=payload.attendance_date,
            subject_id=payload.subject_id,
            semester_id=payload.semester_id,
        )

    # ── Mark single ───────────────────────────────────────────────────────────

    async def mark_single(
        self, payload: AttendanceSingleCreate
    ) -> AttendanceRecord:
        # Check for existing
        existing_result = await self.db.execute(
            select(AttendanceRecord).where(
                AttendanceRecord.student_id      == payload.student_id,
                AttendanceRecord.subject_id      == payload.subject_id,
                AttendanceRecord.attendance_date == payload.attendance_date,
            )
        )
        existing = existing_result.scalar_one_or_none()

        if existing:
            existing.status    = payload.status
            existing.marked_by = payload.marked_by
            await self.db.flush()
            await self.db.refresh(existing)
            return existing

        record = AttendanceRecord(
            student_id=payload.student_id,
            semester_id=payload.semester_id,
            subject_id=payload.subject_id,
            marked_by=payload.marked_by,
            attendance_date=payload.attendance_date,
            status=payload.status,
        )
        self.db.add(record)
        await self.db.flush()
        await self.db.refresh(record)
        return record

    # ── Correct ───────────────────────────────────────────────────────────────

    async def correct(
        self, record_id: uuid.UUID, payload: AttendanceCorrectionRequest
    ) -> AttendanceRecord:
        record = await self.db.get(AttendanceRecord, record_id)
        if not record:
            raise NotFoundException(f"Attendance record not found: {record_id}")

        # Check semester is not locked
        semester_result = await self.db.execute(
            text("SELECT is_locked FROM semesters WHERE id = :id"),
            {"id": str(record.semester_id)},
        )
        row = semester_result.fetchone()
        if row and row[0]:
            raise ValidationException(
                "Cannot correct attendance — semester is locked after result declaration"
            )

        record.status            = payload.new_status
        record.is_corrected      = True
        record.correction_reason = payload.correction_reason
        record.corrected_by      = payload.corrected_by
        record.corrected_at      = datetime.now(timezone.utc)

        await self.db.flush()
        await self.db.refresh(record)
        logger.info("Attendance corrected: id=%s new_status=%s", record_id, payload.new_status)
        return record

    # ── Student attendance report ─────────────────────────────────────────────

    async def get_student_report(
        self,
        student_id: uuid.UUID,
        semester_id: uuid.UUID,
        threshold: float = DEFAULT_THRESHOLD,
    ) -> StudentAttendanceReport:
        student = await self.db.get(Student, student_id)
        if not student or student.is_deleted:
            raise NotFoundException(f"Student not found: {student_id}")

        result = await self.db.execute(
            text("""
                SELECT
                    ar.subject_id,
                    sub.subject_code,
                    sub.subject_name,
                    COUNT(*)                                           AS total_classes,
                    COUNT(*) FILTER (WHERE ar.status = 'present')     AS present_count,
                    COUNT(*) FILTER (WHERE ar.status = 'absent')      AS absent_count,
                    COUNT(*) FILTER (WHERE ar.status IN ('leave','medical_leave'))
                                                                       AS leave_count,
                    ROUND(
                        COUNT(*) FILTER (WHERE ar.status = 'present') * 100.0
                        / NULLIF(COUNT(*), 0), 2
                    )                                                  AS attendance_pct
                FROM attendance_records ar
                JOIN subjects sub ON sub.id = ar.subject_id
                WHERE ar.student_id  = :student_id
                  AND ar.semester_id = :semester_id
                GROUP BY ar.subject_id, sub.subject_code, sub.subject_name
                ORDER BY sub.subject_code
            """),
            {"student_id": str(student_id), "semester_id": str(semester_id)},
        )
        rows = result.fetchall()

        subjects = []
        for row in rows:
            pct = float(row.attendance_pct or 0)
            subjects.append(SubjectAttendanceSummary(
                subject_id=row.subject_id,
                subject_code=row.subject_code,
                subject_name=row.subject_name,
                total_classes=row.total_classes,
                present_count=row.present_count,
                absent_count=row.absent_count,
                leave_count=row.leave_count,
                attendance_pct=pct,
                is_defaulter=pct < threshold,
            ))

        overall = (
            sum(s.attendance_pct for s in subjects) / len(subjects)
            if subjects else 0.0
        )

        return StudentAttendanceReport(
            student_id=student_id,
            admission_number=student.admission_number,
            full_name=student.full_name,
            semester_id=semester_id,
            threshold_pct=threshold,
            subjects=subjects,
            overall_pct=round(overall, 2),
        )

    # ── Absentee report ───────────────────────────────────────────────────────

    async def get_absentees(
        self,
        attendance_date: date,
        semester_id: Optional[uuid.UUID] = None,
        subject_id: Optional[uuid.UUID] = None,
    ) -> AbsenteeReport:
        conditions = ["ar.status IN ('absent','medical_leave')", "ar.attendance_date = :att_date"]
        params: dict = {"att_date": attendance_date}

        if semester_id:
            conditions.append("ar.semester_id = :semester_id")
            params["semester_id"] = str(semester_id)
        if subject_id:
            conditions.append("ar.subject_id = :subject_id")
            params["subject_id"] = str(subject_id)

        where = " AND ".join(conditions)

        result = await self.db.execute(
            text(f"""
                SELECT
                    s.id           AS student_id,
                    s.admission_number,
                    s.full_name,
                    ar.subject_id,
                    sub.subject_code,
                    ar.attendance_date,
                    ar.status
                FROM attendance_records ar
                JOIN students s   ON s.id = ar.student_id
                JOIN subjects sub ON sub.id = ar.subject_id
                WHERE {where}
                ORDER BY sub.subject_code, s.full_name
            """),
            params,
        )
        rows = result.fetchall()

        absentees = [
            AbsenteeEntry(
                student_id=row.student_id,
                admission_number=row.admission_number,
                full_name=row.full_name,
                subject_id=row.subject_id,
                subject_code=row.subject_code,
                attendance_date=row.attendance_date,
                status=row.status,
            )
            for row in rows
        ]

        return AbsenteeReport(
            date=attendance_date,
            absentees=absentees,
            total=len(absentees),
        )

    # ── Defaulter report ──────────────────────────────────────────────────────

    async def get_defaulters(
        self,
        semester_id: uuid.UUID,
        threshold: float = DEFAULT_THRESHOLD,
        batch_id: Optional[uuid.UUID] = None,
    ) -> List[DefaulterEntry]:
        params: dict = {
            "semester_id": str(semester_id),
            "threshold": threshold,
        }

        batch_filter = ""
        if batch_id:
            batch_filter = "AND s.batch_id = :batch_id"
            params["batch_id"] = str(batch_id)

        result = await self.db.execute(
            text(f"""
                SELECT
                    s.id           AS student_id,
                    s.admission_number,
                    s.full_name,
                    ar.subject_id,
                    sub.subject_code,
                    sub.subject_name,
                    COUNT(*)       AS total_classes,
                    COUNT(*) FILTER (WHERE ar.status = 'present') AS present_count,
                    ROUND(
                        COUNT(*) FILTER (WHERE ar.status = 'present') * 100.0
                        / NULLIF(COUNT(*), 0), 2
                    )              AS attendance_pct
                FROM attendance_records ar
                JOIN students s   ON s.id  = ar.student_id
                JOIN subjects sub ON sub.id = ar.subject_id
                WHERE ar.semester_id = :semester_id
                  AND s.is_deleted   = FALSE
                  {batch_filter}
                GROUP BY s.id, s.admission_number, s.full_name,
                         ar.subject_id, sub.subject_code, sub.subject_name
                HAVING ROUND(
                    COUNT(*) FILTER (WHERE ar.status = 'present') * 100.0
                    / NULLIF(COUNT(*), 0), 2
                ) < :threshold
                ORDER BY attendance_pct ASC, s.full_name
            """),
            params,
        )
        rows = result.fetchall()

        return [
            DefaulterEntry(
                student_id=row.student_id,
                admission_number=row.admission_number,
                full_name=row.full_name,
                subject_id=row.subject_id,
                subject_code=row.subject_code,
                subject_name=row.subject_name,
                total_classes=row.total_classes,
                present_count=row.present_count,
                attendance_pct=float(row.attendance_pct or 0),
                shortage=round(threshold - float(row.attendance_pct or 0), 2),
            )
            for row in rows
        ]

    # ── Monthly report ────────────────────────────────────────────────────────

    async def get_monthly_report(
        self,
        semester_id: uuid.UUID,
        month: int,
        year: int,
        subject_id: Optional[uuid.UUID] = None,
    ) -> dict:
        params: dict = {
            "semester_id": str(semester_id),
            "month": month,
            "year": year,
        }

        subject_filter = ""
        if subject_id:
            subject_filter = "AND ar.subject_id = :subject_id"
            params["subject_id"] = str(subject_id)

        result = await self.db.execute(
            text(f"""
                SELECT
                    s.id           AS student_id,
                    s.admission_number,
                    s.full_name,
                    ar.subject_id,
                    sub.subject_code,
                    sub.subject_name,
                    COUNT(*)       AS total_classes,
                    COUNT(*) FILTER (WHERE ar.status = 'present') AS present_count,
                    COUNT(*) FILTER (WHERE ar.status = 'absent')  AS absent_count,
                    ROUND(
                        COUNT(*) FILTER (WHERE ar.status = 'present') * 100.0
                        / NULLIF(COUNT(*), 0), 2
                    )              AS attendance_pct
                FROM attendance_records ar
                JOIN students s   ON s.id  = ar.student_id
                JOIN subjects sub ON sub.id = ar.subject_id
                WHERE ar.semester_id = :semester_id
                  AND EXTRACT(MONTH FROM ar.attendance_date) = :month
                  AND EXTRACT(YEAR  FROM ar.attendance_date) = :year
                  AND s.is_deleted = FALSE
                  {subject_filter}
                GROUP BY s.id, s.admission_number, s.full_name,
                         ar.subject_id, sub.subject_code, sub.subject_name
                ORDER BY sub.subject_code, s.full_name
            """),
            params,
        )
        rows = result.fetchall()

        return {
            "semester_id": str(semester_id),
            "month": month,
            "year": year,
            "total_records": len(rows),
            "records": [dict(r._mapping) for r in rows],
        }

    # ── CSV upload (synchronous) ───────────────────────────────────────────────

    async def process_csv(
        self,
        file: UploadFile,
        semester_id: uuid.UUID,
        faculty_id: uuid.UUID,
    ) -> dict:
        """
        Process a CSV file synchronously.

        Expected CSV format (with header row):
        admission_number, subject_code, date (YYYY-MM-DD), status

        Example:
        CO21001, CS701, 2024-09-05, present
        CO21002, CS701, 2024-09-05, absent
        """
        contents = await file.read()
        text_content = contents.decode("utf-8")
        reader = csv.DictReader(io.StringIO(text_content))

        # Validate headers
        required_headers = {"admission_number", "subject_code", "date", "status"}
        if not reader.fieldnames:
            raise ValidationException("CSV file is empty or has no headers")

        actual_headers = {h.strip().lower() for h in reader.fieldnames}
        missing = required_headers - actual_headers
        if missing:
            raise ValidationException(
                f"CSV missing required columns: {', '.join(missing)}",
                detail={"missing_columns": list(missing)},
            )

        # Build lookup caches to avoid N+1 queries
        students_cache: dict = {}
        subjects_cache: dict = {}

        success = 0
        errors  = []
        row_num = 1

        for row in reader:
            row_num += 1
            try:
                adm_num      = row.get("admission_number", "").strip()
                subject_code = row.get("subject_code", "").strip()
                date_str     = row.get("date", "").strip()
                status_str   = row.get("status", "").strip().lower()

                # Validate status
                valid_statuses = {s.value for s in AttendanceStatus}
                if status_str not in valid_statuses:
                    errors.append({
                        "row": row_num,
                        "admission_number": adm_num,
                        "error": f"Invalid status '{status_str}'. Must be one of: {', '.join(valid_statuses)}",
                    })
                    continue

                # Parse date
                try:
                    att_date = date.fromisoformat(date_str)
                except ValueError:
                    errors.append({
                        "row": row_num,
                        "admission_number": adm_num,
                        "error": f"Invalid date format '{date_str}'. Use YYYY-MM-DD",
                    })
                    continue

                if att_date > date.today():
                    errors.append({
                        "row": row_num,
                        "admission_number": adm_num,
                        "error": "Attendance date cannot be in the future",
                    })
                    continue

                # Lookup student
                if adm_num not in students_cache:
                    result = await self.db.execute(
                        text("SELECT id FROM students WHERE roll_number = :adm AND is_deleted = FALSE"),
                        {"adm": adm_num},
                    )
                    s_row = result.fetchone()
                    students_cache[adm_num] = s_row[0] if s_row else None

                student_id = students_cache[adm_num]
                if not student_id:
                    errors.append({
                        "row": row_num,
                        "admission_number": adm_num,
                        "error": f"Student '{adm_num}' not found",
                    })
                    continue

                # Lookup subject
                if subject_code not in subjects_cache:
                    result = await self.db.execute(
                        text("SELECT id FROM subjects WHERE subject_code = :code"),
                        {"code": subject_code},
                    )
                    sub_row = result.fetchone()
                    subjects_cache[subject_code] = sub_row[0] if sub_row else None

                subject_id = subjects_cache[subject_code]
                if not subject_id:
                    errors.append({
                        "row": row_num,
                        "admission_number": adm_num,
                        "error": f"Subject '{subject_code}' not found",
                    })
                    continue

                # Upsert attendance record
                existing_result = await self.db.execute(
                    select(AttendanceRecord).where(
                        AttendanceRecord.student_id      == student_id,
                        AttendanceRecord.subject_id      == subject_id,
                        AttendanceRecord.attendance_date == att_date,
                    )
                )
                existing = existing_result.scalar_one_or_none()

                if existing:
                    existing.status    = AttendanceStatus(status_str)
                    existing.marked_by = faculty_id
                else:
                    record = AttendanceRecord(
                        student_id=student_id,
                        semester_id=semester_id,
                        subject_id=subject_id,
                        marked_by=faculty_id,
                        attendance_date=att_date,
                        status=AttendanceStatus(status_str),
                    )
                    self.db.add(record)

                await self.db.flush()
                success += 1

            except Exception as exc:
                await self.db.rollback()
                errors.append({
                    "row": row_num,
                    "error": str(exc),
                })

        logger.info(
            "CSV import: file=%s success=%d errors=%d",
            file.filename, success, len(errors),
        )

        return {
            "file_name":    file.filename,
            "total_rows":   row_num - 1,
            "success_rows": success,
            "error_rows":   len(errors),
            "errors":       errors,
        }


# =============================================================================
# Dependency
# =============================================================================

async def get_attendance_service(
    db: AsyncSession = Depends(get_db),
) -> AttendanceService:
    return AttendanceService(db)


# =============================================================================
# Routes
# =============================================================================

@router.post(
    "/bulk",
    status_code=status.HTTP_201_CREATED,
    summary="Mark attendance for an entire class session",
)
async def mark_bulk_attendance(
    payload: AttendanceBulkCreate,
    service: AttendanceService = Depends(get_attendance_service),
) -> dict:
    """
    Mark attendance for all students in a class in one request.
    Accepts a list of student_id + status pairs for one subject on one date.
    Re-submitting the same date/subject updates existing records.
    """
    result = await service.mark_bulk(payload)
    return success_response(
        data=result.model_dump(),
        message=f"Attendance marked — {result.inserted} inserted, {result.updated} updated",
    )


@router.post(
    "/single",
    status_code=status.HTTP_201_CREATED,
    summary="Mark attendance for a single student",
)
async def mark_single_attendance(
    payload: AttendanceSingleCreate,
    service: AttendanceService = Depends(get_attendance_service),
) -> dict:
    record = await service.mark_single(payload)
    return success_response(
        data=AttendanceRecordResponse.model_validate(record),
        message="Attendance marked successfully",
    )


@router.put(
    "/{record_id}/correct",
    summary="Correct a marked attendance entry",
)
async def correct_attendance(
    record_id: uuid.UUID,
    payload: AttendanceCorrectionRequest,
    service: AttendanceService = Depends(get_attendance_service),
) -> dict:
    """
    Correct an attendance entry. Records who corrected it and when.
    Cannot correct entries in a locked semester.
    """
    record = await service.correct(record_id, payload)
    return success_response(
        data=AttendanceRecordResponse.model_validate(record),
        message="Attendance corrected successfully",
    )


@router.get(
    "/student/{student_id}",
    summary="Get attendance report for a student",
)
async def get_student_attendance(
    student_id: uuid.UUID,
    semester_id: uuid.UUID = Query(..., description="Semester UUID"),
    threshold: float = Query(default=75.0, ge=0, le=100),
    service: AttendanceService = Depends(get_attendance_service),
) -> dict:
    """
    Returns attendance percentage per subject for a student in a semester.
    Marks each subject as defaulter if below the threshold (default 75%).
    """
    report = await service.get_student_report(student_id, semester_id, threshold)
    return success_response(
        data=report.model_dump(),
        message="Student attendance report generated",
    )


@router.get(
    "/report/absentees",
    summary="Get absentee list for a specific date",
)
async def get_absentee_report(
    attendance_date: date = Query(..., examples=["2024-09-05"]),
    semester_id: Optional[uuid.UUID] = Query(default=None),
    subject_id: Optional[uuid.UUID]  = Query(default=None),
    service: AttendanceService = Depends(get_attendance_service),
) -> dict:
    """Returns all absent/medical-leave students for a given date."""
    report = await service.get_absentees(attendance_date, semester_id, subject_id)
    return success_response(
        data=report.model_dump(),
        message=f"{report.total} absentee(s) on {attendance_date}",
    )


@router.get(
    "/report/defaulters",
    summary="Get defaulter list for a semester",
)
async def get_defaulter_report(
    semester_id: uuid.UUID = Query(...),
    threshold: float = Query(default=75.0, ge=0, le=100),
    batch_id: Optional[uuid.UUID] = Query(default=None),
    service: AttendanceService = Depends(get_attendance_service),
) -> dict:
    """
    Returns all students whose attendance is below the threshold
    in any subject for the given semester.
    Default threshold is 75%.
    """
    defaulters = await service.get_defaulters(semester_id, threshold, batch_id)
    return success_response(
        data=[d.model_dump() for d in defaulters],
        message=f"{len(defaulters)} defaulter(s) found below {threshold}%",
    )


@router.get(
    "/report/monthly",
    summary="Monthly attendance report",
)
async def get_monthly_report(
    semester_id: uuid.UUID = Query(...),
    month: int = Query(..., ge=1, le=12),
    year: int  = Query(..., ge=2000),
    subject_id: Optional[uuid.UUID] = Query(default=None),
    service: AttendanceService = Depends(get_attendance_service),
) -> dict:
    """Subject-wise monthly attendance summary for a semester."""
    report = await service.get_monthly_report(semester_id, month, year, subject_id)
    return success_response(
        data=report,
        message=f"Monthly report for {month}/{year}",
    )


@router.post(
    "/upload/csv",
    status_code=status.HTTP_201_CREATED,
    summary="Upload attendance CSV file",
)
async def upload_attendance_csv(
    semester_id: uuid.UUID = Query(..., description="Semester UUID"),
    faculty_id:  uuid.UUID = Query(..., description="Faculty UUID (who is uploading)"),
    file: UploadFile = File(..., description="CSV file with columns: admission_number, subject_code, date, status"),
    service: AttendanceService = Depends(get_attendance_service),
) -> dict:
    """
    Upload a CSV file to bulk-mark attendance.

    **CSV format** (must have header row):
    ```
    admission_number,subject_code,date,status
    CO21001,CS701,2024-09-05,present
    CO21002,CS701,2024-09-05,absent
    CO21003,CS701,2024-09-05,medical_leave
    ```

    **Valid status values:** present, absent, leave, medical_leave

    Processes synchronously and returns a full result with any row-level errors.
    """
    if not file.filename or not file.filename.endswith(".csv"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Only .csv files are accepted",
        )

    result = await service.process_csv(file, semester_id, faculty_id)
    return success_response(
        data=result,
        message=f"CSV processed — {result['success_rows']} rows imported, "
                f"{result['error_rows']} errors",
    )