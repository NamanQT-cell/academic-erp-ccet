"""
app/core/responses.py
~~~~~~~~~~~~~~~~~~~~~
Standardised JSON response envelope used by every API endpoint.

Every response from this API looks like:

  Success:
    {
      "success": true,
      "message": "Students retrieved successfully",
      "data": { ... },
      "pagination": { "page": 1, "limit": 20, "total": 150, "pages": 8 }
    }

  Error:
    {
      "success": false,
      "error":   "NOT_FOUND",
      "detail":  "Student not found: ADM-2024-CS-001"
    }
"""

from typing import Any, Optional
from pydantic import BaseModel


# =============================================================================
# Pagination metadata
# =============================================================================

class PaginationMeta(BaseModel):
    page: int
    limit: int
    total: int
    pages: int

    @classmethod
    def build(cls, *, page: int, limit: int, total: int) -> "PaginationMeta":
        import math
        return cls(
            page=page,
            limit=limit,
            total=total,
            pages=math.ceil(total / limit) if limit > 0 else 0,
        )


# =============================================================================
# Response envelope
# =============================================================================

class APIResponse(BaseModel):
    success: bool = True
    message: str = "OK"
    data: Optional[Any] = None
    pagination: Optional[PaginationMeta] = None


class ErrorResponse(BaseModel):
    success: bool = False
    error: str
    detail: Optional[Any] = None


# =============================================================================
# Helper constructors
# =============================================================================

def success_response(
    data: Any = None,
    message: str = "OK",
    pagination: Optional[PaginationMeta] = None,
) -> dict:
    return APIResponse(
        success=True,
        message=message,
        data=data,
        pagination=pagination,
    ).model_dump(exclude_none=True)


def error_response(error: str, detail: Any = None) -> dict:
    return ErrorResponse(
        success=False,
        error=error,
        detail=detail,
    ).model_dump(exclude_none=True)