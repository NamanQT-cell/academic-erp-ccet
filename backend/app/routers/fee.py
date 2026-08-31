"""
app/routers/fee.py
~~~~~~~~~~~~~~~~~~
FastAPI router for the Fee Management module.

Endpoint map
────────────
  Fee Categories
    POST   /fees/categories               Create fee category
    GET    /fees/categories               List all categories

  Fee Structures
    POST   /fees/structures               Create fee structure
    GET    /fees/structures               List with filters
    PUT    /fees/structures/{id}          Update amount / due date
    DELETE /fees/structures/{id}          Deactivate

  Fee Ledger
    GET    /fees/ledger/student/{id}      Full ledger for a student
    POST   /fees/ledger/generate          Bulk generate for a batch+semester
    POST   /fees/ledger/{id}/waiver       Apply waiver

  Payments
    POST   /fees/payments                 Record a payment
    GET    /fees/payments/{id}            Get payment detail
    PATCH  /fees/payments/{id}/reverse    Reverse a payment

  Reports
    GET    /fees/reports/dues             Pending dues report
    GET    /fees/reports/collection       Collection summary
"""

from __future__ import annotations

import logging
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import List, Optional, Sequence

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import and_, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import (
    AlreadyExistsException,
    NotFoundException,
    ValidationException,
)
from app.core.responses import PaginationMeta, success_response
from app.database import get_db
from app.models.fee import FeeCategory, FeeLedger, FeePayment, FeeStatus, FeeStructure
from app.models.student import Student
from app.schemas.fee import (
    BulkLedgerGenerateRequest,
    DuesSummaryResponse,
    FeeCategoryCreate,
    FeeCategoryResponse,
    FeeLedgerResponse,
    FeePaymentCreate,
    FeePaymentResponse,
    FeeStructureCreate,
    FeeStructureResponse,
    ReversalRequest,
    WaiverRequest,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/fees", tags=["Fee Management"])


# =============================================================================
# Receipt number generator
# =============================================================================

async def _generate_receipt_number(db: AsyncSession) -> str:
    """Generate unique receipt number: RCP-{YEAR}-{SEQ:04d}"""
    from sqlalchemy import text

    year = date.today().year
    key  = f"receipt-{year}"

    await db.execute(
        text(
            "INSERT INTO sequences (sequence_key, last_value) "
            "VALUES (:key, 0) ON CONFLICT (sequence_key) DO NOTHING"
        ),
        {"key": key},
    )
    result = await db.execute(
        text(
            "UPDATE sequences SET last_value = last_value + 1, "
            "updated_at = NOW() WHERE sequence_key = :key RETURNING last_value"
        ),
        {"key": key},
    )
    seq = result.fetchone()[0]
    return f"RCP-{year}-{seq:04d}"


# =============================================================================
# FeeService
# =============================================================================

class FeeService:

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    # ── Fee Categories ────────────────────────────────────────────────────────

    async def create_category(self, payload: FeeCategoryCreate) -> FeeCategory:
        existing = await self.db.execute(
            select(FeeCategory).where(FeeCategory.code == payload.code)
        )
        if existing.scalar_one_or_none():
            raise AlreadyExistsException(
                f"Fee category with code '{payload.code}' already exists",
                detail={"field": "code", "value": payload.code},
            )
        cat = FeeCategory(
            name=payload.name,
            code=payload.code,
            description=payload.description,
            is_mandatory=payload.is_mandatory,
            display_order=payload.display_order,
        )
        self.db.add(cat)
        await self.db.flush()
        await self.db.refresh(cat)
        logger.info("FeeCategory created: %s", cat.code)
        return cat

    async def list_categories(self, active_only: bool = True) -> Sequence[FeeCategory]:
        stmt = select(FeeCategory).order_by(FeeCategory.display_order)
        if active_only:
            stmt = stmt.where(FeeCategory.is_active.is_(True))
        result = await self.db.execute(stmt)
        return result.scalars().all()

    # ── Fee Structures ────────────────────────────────────────────────────────

    async def create_structure(
        self, payload: FeeStructureCreate, created_by: str
    ) -> FeeStructure:
        existing = await self.db.execute(
            select(FeeStructure).where(
                FeeStructure.fee_cat_id    == payload.fee_cat_id,
                FeeStructure.course_id     == payload.course_id,
                FeeStructure.semester_id   == payload.semester_id,
                FeeStructure.academic_year == payload.academic_year,
            )
        )
        if existing.scalar_one_or_none():
            raise AlreadyExistsException(
                "A fee structure for this category/course/semester/year already exists",
            )
        struct = FeeStructure(
            fee_cat_id=payload.fee_cat_id,
            course_id=payload.course_id,
            semester_id=payload.semester_id,
            academic_year=payload.academic_year,
            amount=payload.amount,
            fine_per_day=payload.fine_per_day,
            due_date=payload.due_date,
            remarks=payload.remarks,
            created_by=created_by,
        )
        self.db.add(struct)
        await self.db.flush()
        await self.db.refresh(struct)
        logger.info("FeeStructure created: id=%s amount=%s", struct.id, struct.amount)
        return struct

    async def list_structures(
        self,
        course_id: Optional[uuid.UUID] = None,
        semester_id: Optional[uuid.UUID] = None,
        academic_year: Optional[int] = None,
        active_only: bool = True,
    ) -> Sequence[FeeStructure]:
        stmt = select(FeeStructure)
        if active_only:
            stmt = stmt.where(FeeStructure.is_active.is_(True))
        if course_id:
            stmt = stmt.where(FeeStructure.course_id == course_id)
        if semester_id:
            stmt = stmt.where(FeeStructure.semester_id == semester_id)
        if academic_year:
            stmt = stmt.where(FeeStructure.academic_year == academic_year)
        result = await self.db.execute(stmt.order_by(FeeStructure.due_date))
        return result.scalars().all()

    async def update_structure(
        self,
        structure_id: uuid.UUID,
        amount: Optional[Decimal],
        fine_per_day: Optional[Decimal],
        due_date: Optional[date],
        remarks: Optional[str],
    ) -> FeeStructure:
        struct = await self.db.get(FeeStructure, structure_id)
        if not struct or not struct.is_active:
            raise NotFoundException(f"Fee structure not found: {structure_id}")
        if amount is not None:
            struct.amount = amount
        if fine_per_day is not None:
            struct.fine_per_day = fine_per_day
        if due_date is not None:
            struct.due_date = due_date
        if remarks is not None:
            struct.remarks = remarks
        await self.db.flush()
        await self.db.refresh(struct)
        return struct

    async def deactivate_structure(self, structure_id: uuid.UUID) -> None:
        struct = await self.db.get(FeeStructure, structure_id)
        if not struct:
            raise NotFoundException(f"Fee structure not found: {structure_id}")
        struct.is_active = False
        await self.db.flush()

    # ── Fee Ledger ────────────────────────────────────────────────────────────

    async def get_student_ledger(
        self, student_id: uuid.UUID
    ) -> Sequence[FeeLedger]:
        student = await self.db.get(Student, student_id)
        if not student or student.is_deleted:
            raise NotFoundException(f"Student not found: {student_id}")

        result = await self.db.execute(
            select(FeeLedger)
            .where(FeeLedger.student_id == student_id)
            .order_by(FeeLedger.due_date)
            .options(selectinload(FeeLedger.payments))
        )
        return result.scalars().all()

    async def bulk_generate_ledger(
        self, payload: BulkLedgerGenerateRequest
    ) -> dict:
        """
        Generate fee ledger entries for all active students in a batch
        based on fee structures for their course and semester.
        """
        # Get all active students in the batch
        students_result = await self.db.execute(
            select(Student).where(
                Student.batch_id   == payload.batch_id,
                Student.status     == "active",
                Student.is_deleted.is_(False),
            )
        )
        students = students_result.scalars().all()

        if not students:
            raise ValidationException(
                "No active students found in this batch",
                detail={"batch_id": str(payload.batch_id)},
            )

        # Get fee structures for the course+semester
        course_id = students[0].course_id
        structures_result = await self.db.execute(
            select(FeeStructure).where(
                FeeStructure.course_id     == course_id,
                FeeStructure.semester_id   == payload.semester_id,
                FeeStructure.academic_year == payload.academic_year,
                FeeStructure.is_active.is_(True),
            )
        )
        structures = structures_result.scalars().all()

        if not structures:
            raise ValidationException(
                "No active fee structures found for this course/semester/year",
                detail={
                    "course_id": str(course_id),
                    "semester_id": str(payload.semester_id),
                    "academic_year": payload.academic_year,
                },
            )

        created = 0
        skipped = 0

        for student in students:
            for structure in structures:
                # Skip if ledger entry already exists
                existing = await self.db.execute(
                    select(FeeLedger.id).where(
                        FeeLedger.student_id       == student.id,
                        FeeLedger.fee_structure_id == structure.id,
                    )
                )
                if existing.scalar_one_or_none():
                    skipped += 1
                    continue

                ledger = FeeLedger(
                    student_id=student.id,
                    fee_structure_id=structure.id,
                    amount_due=structure.amount,
                    amount_paid=Decimal("0.00"),
                    fine_amount=Decimal("0.00"),
                    waived_amount=Decimal("0.00"),
                    status=FeeStatus.UNPAID,
                    due_date=structure.due_date,
                )
                self.db.add(ledger)
                created += 1

        await self.db.flush()
        logger.info(
            "Bulk ledger: batch=%s created=%d skipped=%d",
            payload.batch_id, created, skipped,
        )
        return {
            "created": created,
            "skipped": skipped,
            "total_students": len(students),
            "total_structures": len(structures),
        }

    async def apply_waiver(
        self, ledger_id: uuid.UUID, payload: WaiverRequest
    ) -> FeeLedger:
        ledger = await self.db.get(FeeLedger, ledger_id)
        if not ledger:
            raise NotFoundException(f"Ledger entry not found: {ledger_id}")
        if ledger.status == FeeStatus.PAID:
            raise ValidationException("Cannot apply waiver to a fully paid ledger entry")
        if payload.waived_amount > ledger.amount_due:
            raise ValidationException(
                "Waiver amount cannot exceed the amount due",
                detail={
                    "waived_amount": str(payload.waived_amount),
                    "amount_due": str(ledger.amount_due),
                },
            )
        ledger.waived_amount = payload.waived_amount
        ledger.waiver_reason = payload.waiver_reason
        ledger.waived_by     = payload.waived_by
        ledger.recalculate_status()
        await self.db.flush()
        await self.db.refresh(ledger)
        return ledger

    # ── Payments ──────────────────────────────────────────────────────────────

    async def record_payment(self, payload: FeePaymentCreate) -> FeePayment:
        ledger = await self.db.get(FeeLedger, payload.ledger_id)
        if not ledger:
            raise NotFoundException(f"Ledger entry not found: {payload.ledger_id}")
        if ledger.status == FeeStatus.PAID:
            raise ValidationException("This fee is already fully paid")
        if ledger.status == FeeStatus.WAIVED:
            raise ValidationException("This fee has been waived")

        # Recalculate fine before accepting payment
        today = date.today()
        if today > ledger.due_date and ledger.fine_amount == 0:
            from app.models.fee import FeeStructure as FS
            structure = await self.db.get(FS, ledger.fee_structure_id)
            if structure and structure.fine_per_day > 0:
                days_overdue = (today - ledger.due_date).days
                ledger.fine_amount = structure.fine_per_day * days_overdue

        # Validate payment amount does not exceed balance
        current_balance = ledger.balance
        if payload.amount > current_balance:
            raise ValidationException(
                f"Payment amount ({payload.amount}) exceeds outstanding "
                f"balance ({current_balance})",
                detail={
                    "payment_amount": str(payload.amount),
                    "balance": str(current_balance),
                },
            )

        receipt_number = await _generate_receipt_number(self.db)

        payment = FeePayment(
            ledger_id=payload.ledger_id,
            amount=payload.amount,
            payment_mode=payload.payment_mode,
            transaction_ref=payload.transaction_ref,
            receipt_number=receipt_number,
            bank_name=payload.bank_name,
            cheque_number=payload.cheque_number,
            dd_number=payload.dd_number,
            paid_at=payload.paid_at or datetime.now(timezone.utc),
            recorded_by=payload.recorded_by,
        )
        self.db.add(payment)

        # Update ledger
        ledger.amount_paid += payload.amount
        ledger.recalculate_status()

        await self.db.flush()
        await self.db.refresh(payment)
        logger.info(
            "Payment recorded: receipt=%s amount=%s student=%s",
            receipt_number, payload.amount, ledger.student_id,
        )
        return payment

    async def get_payment(self, payment_id: uuid.UUID) -> FeePayment:
        payment = await self.db.get(FeePayment, payment_id)
        if not payment:
            raise NotFoundException(f"Payment not found: {payment_id}")
        return payment

    async def reverse_payment(
        self, payment_id: uuid.UUID, payload: ReversalRequest
    ) -> FeePayment:
        payment = await self.db.get(FeePayment, payment_id)
        if not payment:
            raise NotFoundException(f"Payment not found: {payment_id}")
        if payment.is_reversed:
            raise ValidationException("Payment is already reversed")

        ledger = await self.db.get(FeeLedger, payment.ledger_id)
        if not ledger:
            raise NotFoundException("Associated ledger entry not found")

        payment.is_reversed    = True
        payment.reversal_reason = payload.reversal_reason
        payment.reversed_by    = payload.reversed_by
        payment.reversed_at    = datetime.now(timezone.utc)

        # Reverse the amount from ledger
        ledger.amount_paid -= payment.amount
        if ledger.amount_paid < 0:
            ledger.amount_paid = Decimal("0.00")
        ledger.recalculate_status()

        await self.db.flush()
        await self.db.refresh(payment)
        logger.info("Payment reversed: receipt=%s", payment.receipt_number)
        return payment

    # ── Reports ───────────────────────────────────────────────────────────────

    async def get_dues_report(
        self,
        dept_id: Optional[uuid.UUID] = None,
        batch_id: Optional[uuid.UUID] = None,
        semester_id: Optional[uuid.UUID] = None,
        page: int = 1,
        limit: int = 50,
    ) -> tuple[list, int]:
        from sqlalchemy import text

        conditions = ["fl.status IN ('unpaid','partial','overdue')", "s.is_deleted = FALSE"]
        params: dict = {}

        if dept_id:
            conditions.append("s.dept_id = :dept_id")
            params["dept_id"] = str(dept_id)
        if batch_id:
            conditions.append("s.batch_id = :batch_id")
            params["batch_id"] = str(batch_id)
        if semester_id:
            conditions.append("fl.fee_structure_id IN "
                              "(SELECT id FROM fee_structures WHERE semester_id = :semester_id)")
            params["semester_id"] = str(semester_id)

        where = " AND ".join(conditions)

        count_sql = text(f"""
            SELECT COUNT(DISTINCT s.id)
            FROM fee_ledger fl
            JOIN students s ON s.id = fl.student_id
            JOIN departments d ON d.id = s.dept_id
            JOIN batches b ON b.id = s.batch_id
            WHERE {where}
        """)
        total_row = await self.db.execute(count_sql, params)
        total = total_row.scalar_one()

        params["limit"]  = limit
        params["offset"] = (page - 1) * limit

        data_sql = text(f"""
            SELECT
                s.id           AS student_id,
                s.admission_number,
                s.full_name,
                d.dept_name,
                b.batch_name,
                SUM(fl.amount_due)    AS total_due,
                SUM(fl.amount_paid)   AS total_paid,
                SUM(fl.fine_amount)   AS total_fine,
                SUM(fl.amount_due + fl.fine_amount - fl.amount_paid - fl.waived_amount)
                                      AS total_balance,
                COUNT(*) FILTER (WHERE fl.status IN ('unpaid','partial','overdue'))
                                      AS pending_items
            FROM fee_ledger fl
            JOIN students s    ON s.id = fl.student_id
            JOIN departments d ON d.id = s.dept_id
            JOIN batches b     ON b.id = s.batch_id
            WHERE {where}
            GROUP BY s.id, s.admission_number, s.full_name, d.dept_name, b.batch_name
            ORDER BY total_balance DESC
            LIMIT :limit OFFSET :offset
        """)
        rows_result = await self.db.execute(data_sql, params)
        rows = [dict(r._mapping) for r in rows_result.fetchall()]
        return rows, total

    async def get_collection_summary(
        self,
        from_date: Optional[date] = None,
        to_date: Optional[date] = None,
    ) -> dict:
        from sqlalchemy import text

        params: dict = {}
        conditions = ["is_reversed = FALSE"]
        if from_date:
            conditions.append("paid_at::date >= :from_date")
            params["from_date"] = from_date
        if to_date:
            conditions.append("paid_at::date <= :to_date")
            params["to_date"] = to_date

        where = " AND ".join(conditions)

        sql = text(f"""
            SELECT
                COUNT(*)       AS total_transactions,
                SUM(amount)    AS total_collected,
                payment_mode,
                COUNT(*)       AS mode_count,
                SUM(amount)    AS mode_amount
            FROM fee_payments
            WHERE {where}
            GROUP BY payment_mode
            ORDER BY mode_amount DESC
        """)
        result = await self.db.execute(sql, params)
        rows = [dict(r._mapping) for r in result.fetchall()]

        total = sum(r["mode_amount"] or 0 for r in rows)
        transactions = sum(r["mode_count"] or 0 for r in rows)

        return {
            "total_collected": total,
            "total_transactions": transactions,
            "by_payment_mode": rows,
            "from_date": str(from_date) if from_date else None,
            "to_date": str(to_date) if to_date else None,
        }


# =============================================================================
# Dependency
# =============================================================================

async def get_fee_service(db: AsyncSession = Depends(get_db)) -> FeeService:
    return FeeService(db)


# =============================================================================
# Routes — Fee Categories
# =============================================================================

@router.post(
    "/categories",
    status_code=status.HTTP_201_CREATED,
    summary="Create a fee category",
)
async def create_fee_category(
    payload: FeeCategoryCreate,
    service: FeeService = Depends(get_fee_service),
) -> dict:
    cat = await service.create_category(payload)
    return success_response(
        data=FeeCategoryResponse.model_validate(cat),
        message="Fee category created successfully",
    )


@router.get("/categories", summary="List fee categories")
async def list_fee_categories(
    active_only: bool = Query(default=True),
    service: FeeService = Depends(get_fee_service),
) -> dict:
    cats = await service.list_categories(active_only=active_only)
    return success_response(
        data=[FeeCategoryResponse.model_validate(c) for c in cats],
        message=f"{len(cats)} category(ies) found",
    )


# =============================================================================
# Routes — Fee Structures
# =============================================================================

@router.post(
    "/structures",
    status_code=status.HTTP_201_CREATED,
    summary="Create a fee structure",
)
async def create_fee_structure(
    payload: FeeStructureCreate,
    created_by: str = Query(..., description="Staff username creating this structure"),
    service: FeeService = Depends(get_fee_service),
) -> dict:
    struct = await service.create_structure(payload, created_by)
    return success_response(
        data=FeeStructureResponse.model_validate(struct),
        message="Fee structure created successfully",
    )


@router.get("/structures", summary="List fee structures")
async def list_fee_structures(
    course_id: Optional[uuid.UUID]   = Query(default=None),
    semester_id: Optional[uuid.UUID] = Query(default=None),
    academic_year: Optional[int]     = Query(default=None),
    active_only: bool                = Query(default=True),
    service: FeeService = Depends(get_fee_service),
) -> dict:
    structs = await service.list_structures(
        course_id=course_id,
        semester_id=semester_id,
        academic_year=academic_year,
        active_only=active_only,
    )
    return success_response(
        data=[FeeStructureResponse.model_validate(s) for s in structs],
        message=f"{len(structs)} structure(s) found",
    )


@router.put("/structures/{structure_id}", summary="Update a fee structure")
async def update_fee_structure(
    structure_id: uuid.UUID,
    amount: Optional[Decimal]      = Query(default=None),
    fine_per_day: Optional[Decimal] = Query(default=None),
    due_date: Optional[date]       = Query(default=None),
    remarks: Optional[str]         = Query(default=None),
    service: FeeService = Depends(get_fee_service),
) -> dict:
    struct = await service.update_structure(
        structure_id, amount, fine_per_day, due_date, remarks
    )
    return success_response(
        data=FeeStructureResponse.model_validate(struct),
        message="Fee structure updated",
    )


@router.delete("/structures/{structure_id}", summary="Deactivate a fee structure")
async def deactivate_fee_structure(
    structure_id: uuid.UUID,
    service: FeeService = Depends(get_fee_service),
) -> dict:
    await service.deactivate_structure(structure_id)
    return success_response(
        data={"structure_id": str(structure_id), "is_active": False},
        message="Fee structure deactivated",
    )


# =============================================================================
# Routes — Fee Ledger
# =============================================================================

@router.get(
    "/ledger/student/{student_id}",
    summary="Get full fee ledger for a student",
)
async def get_student_ledger(
    student_id: uuid.UUID,
    service: FeeService = Depends(get_fee_service),
) -> dict:
    ledger_entries = await service.get_student_ledger(student_id)
    return success_response(
        data=[FeeLedgerResponse.model_validate(e) for e in ledger_entries],
        message=f"{len(ledger_entries)} ledger entry(ies) found",
    )


@router.post(
    "/ledger/generate",
    status_code=status.HTTP_201_CREATED,
    summary="Bulk generate fee ledger for a batch and semester",
)
async def bulk_generate_ledger(
    payload: BulkLedgerGenerateRequest,
    service: FeeService = Depends(get_fee_service),
) -> dict:
    result = await service.bulk_generate_ledger(payload)
    return success_response(
        data=result,
        message=f"Ledger generation complete — {result['created']} entries created",
    )


@router.post(
    "/ledger/{ledger_id}/waiver",
    summary="Apply a fee waiver to a ledger entry",
)
async def apply_waiver(
    ledger_id: uuid.UUID,
    payload: WaiverRequest,
    service: FeeService = Depends(get_fee_service),
) -> dict:
    ledger = await service.apply_waiver(ledger_id, payload)
    return success_response(
        data=FeeLedgerResponse.model_validate(ledger),
        message="Waiver applied successfully",
    )


# =============================================================================
# Routes — Payments
# =============================================================================

@router.post(
    "/payments",
    status_code=status.HTTP_201_CREATED,
    summary="Record a fee payment",
)
async def record_payment(
    payload: FeePaymentCreate,
    service: FeeService = Depends(get_fee_service),
) -> dict:
    payment = await service.record_payment(payload)
    return success_response(
        data=FeePaymentResponse.model_validate(payment),
        message=f"Payment recorded — receipt {payment.receipt_number}",
    )


@router.get("/payments/{payment_id}", summary="Get payment details")
async def get_payment(
    payment_id: uuid.UUID,
    service: FeeService = Depends(get_fee_service),
) -> dict:
    payment = await service.get_payment(payment_id)
    return success_response(
        data=FeePaymentResponse.model_validate(payment),
        message="Payment retrieved",
    )


@router.patch(
    "/payments/{payment_id}/reverse",
    summary="Reverse / void a payment",
)
async def reverse_payment(
    payment_id: uuid.UUID,
    payload: ReversalRequest,
    service: FeeService = Depends(get_fee_service),
) -> dict:
    payment = await service.reverse_payment(payment_id, payload)
    return success_response(
        data=FeePaymentResponse.model_validate(payment),
        message="Payment reversed successfully",
    )


# =============================================================================
# Routes — Reports
# =============================================================================

@router.get("/reports/dues", summary="Pending dues report")
async def dues_report(
    dept_id: Optional[uuid.UUID]     = Query(default=None),
    batch_id: Optional[uuid.UUID]    = Query(default=None),
    semester_id: Optional[uuid.UUID] = Query(default=None),
    page: int  = Query(default=1,  ge=1),
    limit: int = Query(default=50, ge=1, le=200),
    service: FeeService = Depends(get_fee_service),
) -> dict:
    rows, total = await service.get_dues_report(
        dept_id=dept_id,
        batch_id=batch_id,
        semester_id=semester_id,
        page=page,
        limit=limit,
    )
    return success_response(
        data=rows,
        message=f"{total} student(s) with pending dues",
        pagination=PaginationMeta.build(page=page, limit=limit, total=total),
    )


@router.get("/reports/collection", summary="Fee collection summary")
async def collection_report(
    from_date: Optional[date] = Query(default=None),
    to_date: Optional[date]   = Query(default=None),
    service: FeeService = Depends(get_fee_service),
) -> dict:
    summary = await service.get_collection_summary(from_date=from_date, to_date=to_date)
    return success_response(
        data=summary,
        message="Collection summary retrieved",
    )