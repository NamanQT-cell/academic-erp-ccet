"""
app/core/exceptions.py
~~~~~~~~~~~~~~~~~~~~~~
Custom exception classes for the Academic ERP system.
All domain exceptions inherit from ERPBaseException so handlers can
catch them in one place.
"""

from typing import Any, Dict, Optional
from fastapi import HTTPException, status


# =============================================================================
# Base exception
# =============================================================================

class ERPBaseException(Exception):
    """Root exception for all ERP-specific errors."""

    def __init__(self, message: str, detail: Optional[Any] = None) -> None:
        self.message = message
        self.detail = detail
        super().__init__(message)


# =============================================================================
# HTTP-mapped exceptions  (converted to HTTPException by the global handler)
# =============================================================================

class NotFoundException(ERPBaseException):
    """Resource not found (404)."""
    status_code = status.HTTP_404_NOT_FOUND


class AlreadyExistsException(ERPBaseException):
    """Duplicate resource (409)."""
    status_code = status.HTTP_409_CONFLICT


class ValidationException(ERPBaseException):
    """Business-rule validation failed (422)."""
    status_code = status.HTTP_422_UNPROCESSABLE_ENTITY


class ForbiddenException(ERPBaseException):
    """Action not permitted for this user/role (403)."""
    status_code = status.HTTP_403_FORBIDDEN


class UnauthorizedException(ERPBaseException):
    """Missing or invalid credentials (401)."""
    status_code = status.HTTP_401_UNAUTHORIZED


class ConflictException(ERPBaseException):
    """State or scheduling conflict (409) — e.g. timetable double-booking."""
    status_code = status.HTTP_409_CONFLICT


class ServiceUnavailableException(ERPBaseException):
    """Upstream service or dependency unavailable (503)."""
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE


# =============================================================================
# Domain-specific exceptions
# =============================================================================

class StudentNotFoundException(NotFoundException):
    def __init__(self, identifier: str) -> None:
        super().__init__(
            message=f"Student not found: {identifier}",
            detail={"identifier": identifier},
        )


class FeePaymentException(ValidationException):
    def __init__(self, message: str) -> None:
        super().__init__(message=message)


class TimetableConflictException(ConflictException):
    def __init__(self, conflicts: list[Dict[str, Any]]) -> None:
        super().__init__(
            message="Timetable scheduling conflict detected",
            detail={"conflicts": conflicts},
        )


class AttendanceDuplicateException(AlreadyExistsException):
    def __init__(self, student_id: str, subject: str, date: str) -> None:
        super().__init__(
            message=f"Attendance already marked for {student_id} / {subject} on {date}",
            detail={"student_id": student_id, "subject_code": subject, "date": date},
        )