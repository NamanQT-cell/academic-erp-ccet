"""
app/routers/documents.py
~~~~~~~~~~~~~~~~~~~~~~~~
Document upload and management endpoints for the Student Admission module.

Endpoints
─────────
  POST   /students/{student_id}/documents          Upload a document
  GET    /students/{student_id}/documents          List all documents
  GET    /students/{student_id}/documents/{doc_id} Get one document detail
  DELETE /students/{student_id}/documents/{doc_id} Remove a document
  PATCH  /students/{student_id}/documents/{doc_id}/verify  Mark as verified
"""

from __future__ import annotations

import logging
import os
import shutil
import uuid
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Path as FPath,
    UploadFile,
    status,
)
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import AlreadyExistsException, NotFoundException
from app.core.responses import success_response
from app.database import get_db
from app.models.document import DocumentType, StudentDocument
from app.models.student import Student

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/students",
    tags=["Student Documents"],
)

# ---------------------------------------------------------------------------
# Allowed file types per document category
# ---------------------------------------------------------------------------
ALLOWED_MIME_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
    "application/pdf",
}

MAX_FILE_SIZE_MB = 5
MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024


# ---------------------------------------------------------------------------
# Response schema
# ---------------------------------------------------------------------------

class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, use_enum_values=True)

    id: uuid.UUID
    student_id: uuid.UUID
    doc_type: DocumentType
    original_name: str
    file_size_kb: Optional[int]
    mime_type: Optional[str]
    is_verified: bool
    verified_by: Optional[str]
    verified_at: Optional[datetime]
    uploaded_at: datetime
    notes: Optional[str]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

async def _get_student_or_404(db: AsyncSession, student_id: uuid.UUID) -> Student:
    student = await db.get(Student, student_id)
    if not student or student.is_deleted:
        raise NotFoundException(
            f"Student not found: {student_id}",
            detail={"student_id": str(student_id)},
        )
    return student


def _save_file(
    upload: UploadFile,
    student_id: uuid.UUID,
    doc_type: DocumentType,
) -> tuple[str, int]:
    """
    Save the uploaded file to local storage.
    Returns (file_path, file_size_kb).
    """
    # Build storage directory: uploads/students/{student_id}/
    storage_root = Path(settings.STORAGE_LOCAL_PATH) / "students" / str(student_id)
    storage_root.mkdir(parents=True, exist_ok=True)

    # Build filename: {doc_type}_{original_extension}
    ext = Path(upload.filename or "file").suffix.lower() or ".bin"
    filename = f"{doc_type.value}{ext}"
    file_path = storage_root / filename

    # Write file
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(upload.file, buffer)

    file_size_kb = int(os.path.getsize(file_path) / 1024)
    # Return relative path from storage root for portability
    relative_path = f"students/{student_id}/{filename}"
    return relative_path, file_size_kb


# ---------------------------------------------------------------------------
# POST /students/{student_id}/documents — Upload
# ---------------------------------------------------------------------------

@router.post(
    "/{student_id}/documents",
    status_code=status.HTTP_201_CREATED,
    summary="Upload a document for a student",
)
async def upload_document(
    student_id: uuid.UUID = FPath(..., description="Student UUID"),
    doc_type: DocumentType = Form(..., description="Type of document"),
    notes: Optional[str] = Form(default=None, description="Optional notes"),
    file: UploadFile = File(..., description="File to upload (PDF or image, max 5 MB)"),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Upload a document for a student.

    Accepted document types: `aadhaar`, `tenth_marksheet`, `twelfth_marksheet`,
    `migration_certificate`, `character_certificate`, `photograph`, `other`

    Accepted file formats: PDF, JPEG, PNG, WEBP — maximum 5 MB.

    Only one file per document type is allowed. Uploading the same type again
    will return a 409 error. Delete the existing document first if you need
    to replace it.
    """
    # Verify student exists
    await _get_student_or_404(db, student_id)

    # Validate MIME type
    if file.content_type not in ALLOWED_MIME_TYPES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"File type '{file.content_type}' not allowed. "
                   f"Accepted: PDF, JPEG, PNG, WEBP.",
        )

    # Validate file size
    file.file.seek(0, 2)               # seek to end
    size = file.file.tell()
    file.file.seek(0)                  # reset
    if size > MAX_FILE_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"File too large. Maximum size is {MAX_FILE_SIZE_MB} MB.",
        )

    # Check for duplicate doc_type
    existing = await db.execute(
        select(StudentDocument).where(
            StudentDocument.student_id == student_id,
            StudentDocument.doc_type == doc_type,
        )
    )
    if existing.scalar_one_or_none() is not None:
        raise AlreadyExistsException(
            f"A '{doc_type.value}' document already exists for this student. "
            "Delete it first before uploading a new one.",
            detail={"doc_type": doc_type.value, "student_id": str(student_id)},
        )

    # Save file to storage
    file_path, file_size_kb = _save_file(file, student_id, doc_type)

    # Create DB record
    doc = StudentDocument(
        student_id=student_id,
        doc_type=doc_type,
        file_path=file_path,
        original_name=file.filename or f"{doc_type.value}",
        file_size_kb=file_size_kb,
        mime_type=file.content_type,
        notes=notes,
        is_verified=False,
    )
    db.add(doc)
    await db.flush()
    await db.refresh(doc)

    logger.info(
        "Document uploaded: student=%s type=%s file=%s",
        student_id, doc_type.value, file_path,
    )

    return success_response(
        data=DocumentResponse.model_validate(doc),
        message=f"'{doc_type.value}' uploaded successfully",
    )


# ---------------------------------------------------------------------------
# GET /students/{student_id}/documents — List all
# ---------------------------------------------------------------------------

@router.get(
    "/{student_id}/documents",
    status_code=status.HTTP_200_OK,
    summary="List all documents for a student",
)
async def list_documents(
    student_id: uuid.UUID = FPath(..., description="Student UUID"),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Return all uploaded documents for a student along with their
    verification status.
    """
    await _get_student_or_404(db, student_id)

    result = await db.execute(
        select(StudentDocument)
        .where(StudentDocument.student_id == student_id)
        .order_by(StudentDocument.uploaded_at.desc())
    )
    docs: List[StudentDocument] = list(result.scalars().all())

    return success_response(
        data=[DocumentResponse.model_validate(d) for d in docs],
        message=f"{len(docs)} document(s) found",
    )


# ---------------------------------------------------------------------------
# GET /students/{student_id}/documents/{doc_id} — Get one
# ---------------------------------------------------------------------------

@router.get(
    "/{student_id}/documents/{doc_id}",
    status_code=status.HTTP_200_OK,
    summary="Get details of a specific document",
)
async def get_document(
    student_id: uuid.UUID = FPath(..., description="Student UUID"),
    doc_id: uuid.UUID = FPath(..., description="Document UUID"),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Return details for one specific document."""
    await _get_student_or_404(db, student_id)

    result = await db.execute(
        select(StudentDocument).where(
            StudentDocument.id == doc_id,
            StudentDocument.student_id == student_id,
        )
    )
    doc = result.scalar_one_or_none()
    if not doc:
        raise NotFoundException(
            "Document not found",
            detail={"doc_id": str(doc_id), "student_id": str(student_id)},
        )

    return success_response(
        data=DocumentResponse.model_validate(doc),
        message="Document retrieved successfully",
    )


# ---------------------------------------------------------------------------
# DELETE /students/{student_id}/documents/{doc_id} — Remove
# ---------------------------------------------------------------------------

@router.delete(
    "/{student_id}/documents/{doc_id}",
    status_code=status.HTTP_200_OK,
    summary="Delete a document",
)
async def delete_document(
    student_id: uuid.UUID = FPath(..., description="Student UUID"),
    doc_id: uuid.UUID = FPath(..., description="Document UUID"),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Delete a document record and remove the file from storage.
    Verified documents cannot be deleted.
    """
    await _get_student_or_404(db, student_id)

    result = await db.execute(
        select(StudentDocument).where(
            StudentDocument.id == doc_id,
            StudentDocument.student_id == student_id,
        )
    )
    doc = result.scalar_one_or_none()
    if not doc:
        raise NotFoundException(
            "Document not found",
            detail={"doc_id": str(doc_id)},
        )

    if doc.is_verified:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Verified documents cannot be deleted. Contact an administrator.",
        )

    # Remove file from disk
    try:
        full_path = Path(settings.STORAGE_LOCAL_PATH) / doc.file_path
        if full_path.exists():
            full_path.unlink()
    except Exception as exc:
        logger.warning("Could not delete file %s: %s", doc.file_path, exc)

    await db.delete(doc)
    await db.flush()

    logger.info("Document deleted: id=%s student=%s", doc_id, student_id)

    return success_response(
        data={"doc_id": str(doc_id), "deleted": True},
        message="Document deleted successfully",
    )


# ---------------------------------------------------------------------------
# PATCH /students/{student_id}/documents/{doc_id}/verify — Verify
# ---------------------------------------------------------------------------

class VerifyRequest(BaseModel):
    verified_by: str
    notes: Optional[str] = None


@router.patch(
    "/{student_id}/documents/{doc_id}/verify",
    status_code=status.HTTP_200_OK,
    summary="Mark a document as verified",
)
async def verify_document(
    student_id: uuid.UUID = FPath(..., description="Student UUID"),
    doc_id: uuid.UUID = FPath(..., description="Document UUID"),
    payload: VerifyRequest = ...,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Mark a document as verified by an admin or staff member.
    Records who verified it and when.
    """
    await _get_student_or_404(db, student_id)

    result = await db.execute(
        select(StudentDocument).where(
            StudentDocument.id == doc_id,
            StudentDocument.student_id == student_id,
        )
    )
    doc = result.scalar_one_or_none()
    if not doc:
        raise NotFoundException(
            "Document not found",
            detail={"doc_id": str(doc_id)},
        )

    if doc.is_verified:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Document is already verified.",
        )

    from datetime import timezone
    doc.is_verified = True
    doc.verified_by = payload.verified_by
    doc.verified_at = datetime.now(timezone.utc)
    if payload.notes:
        doc.notes = payload.notes

    await db.flush()
    await db.refresh(doc)

    logger.info(
        "Document verified: id=%s by=%s", doc_id, payload.verified_by
    )

    return success_response(
        data=DocumentResponse.model_validate(doc),
        message="Document verified successfully",
    )
