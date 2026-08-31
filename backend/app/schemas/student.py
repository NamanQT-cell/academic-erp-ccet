"""
app/schemas/student.py
~~~~~~~~~~~~~~~~~~~~~~
Pydantic v2 request / response schemas for the Student module.

Schema hierarchy
────────────────

  StudentBase          — shared field declarations and all validators
      │
      ├── StudentCreate    — POST /students  (all required fields, no id/timestamps)
      │
      ├── StudentUpdate    — PUT  /students/{id}  (every field Optional for partial update)
      │
      └── StudentResponse  — returned by every endpoint  (full row + computed fields)
               │
               └── StudentListResponse  — thin projection for paginated lists

Design principles
─────────────────
- Every validator in this file is the single source of truth for business
  rules.  The DB constraints (chk_mobile, chk_pincode, chk_dob …) are mirrors
  of these rules; Pydantic catches bad data at the request boundary so the DB
  never sees invalid input.
- ``model_config = ConfigDict(from_attributes=True)`` on StudentResponse lets
  Pydantic read directly from a SQLAlchemy ORM instance returned by a service
  method — no manual .to_dict() conversion needed.
- Field names in schemas match the ORM's hybrid property names
  (``first_name``, ``last_name``, ``phone``, ``date_of_birth``, ``department_id``)
  so callers never see internal column names like ``full_name``, ``mobile``,
  ``dob``, or ``dept_id``.
- ``StudentUpdate`` uses ``model_validator(mode="after")`` to guarantee that
  a partial update payload still results in a coherent ``full_name`` — if only
  ``first_name`` is supplied, the model enforces that ``last_name`` is also
  present (or vice-versa), preventing half-empty names.
"""

from __future__ import annotations

import re
import uuid
from datetime import date, datetime
from typing import Annotated, Any, Optional

from pydantic import (
    AliasChoices,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    PrivateAttr,
    computed_field,
    field_validator,
    model_validator,
)
from pydantic.functional_validators import AfterValidator

from app.models.student import (
    BloodGroupType,
    CategoryType,
    GenderType,
    StudentStatus,
)


# =============================================================================
# Reusable annotated types
# =============================================================================

def _check_indian_mobile(v: str) -> str:
    """Validator function used in the IndianMobile annotated type."""
    v = v.strip()
    if not re.fullmatch(r"[6-9][0-9]{9}", v):
        raise ValueError(
            "Must be a 10-digit Indian mobile number starting with 6, 7, 8, or 9"
        )
    return v


def _check_pincode(v: str) -> str:
    """Validator function used in the IndianPincode annotated type."""
    v = v.strip()
    if not re.fullmatch(r"[1-9][0-9]{5}", v):
        raise ValueError("Must be a valid 6-digit Indian PIN code (first digit 1–9)")
    return v


# ``Annotated`` types reused across multiple schemas so the rules are
# declared exactly once.
IndianMobile = Annotated[str, AfterValidator(_check_indian_mobile)]
IndianPincode = Annotated[str, AfterValidator(_check_pincode)]

# Name field: 2–150 chars, strip whitespace, no leading/trailing spaces
PersonName = Annotated[str, Field(min_length=2, max_length=150)]

# Admission number: ADM-YYYY-DEPT-NNN  e.g. ADM-2024-CS-001
AdmissionNumberStr = Annotated[
    str,
    Field(
        min_length=8,
        max_length=30,
        pattern=r"^ADM-\d{4}-[A-Z]{2,10}-\d{3,6}$",
        examples=["ADM-2024-CS-001"],
    ),
]

# Roll number: e.g. CS24001
RollNumberStr = Annotated[
    str,
    Field(
        min_length=5,
        max_length=20,
        pattern=r"^[A-Z]{2,6}\d{5,8}$",
        examples=["CS24001"],
    ),
]


# =============================================================================
# Shared base — field declarations and field-level validators
# =============================================================================

class StudentBase(BaseModel):
    """
    Abstract base carrying every field that both StudentCreate and StudentUpdate
    share.  Not instantiated directly.

    Naming note
    ───────────
    All field names here use the public API names (first_name, last_name, phone,
    date_of_birth, department_id).  The service layer maps these to ORM column
    names before writing to the database.
    """

    # ── Personal ──────────────────────────────────────────────────────────────
    first_name: Optional[PersonName] = Field(
        default=None,
        examples=["Arjun"],
        description="Given name — combined with last_name to form full_name in the DB",
    )

    last_name: Optional[PersonName] = Field(
        default=None,
        examples=["Mehta"],
        description="Family name — combined with first_name to form full_name in the DB",
    )

    father_name: Optional[PersonName] = Field(
        default=None,
        examples=["Rajesh Mehta"],
        description="Father's full name as on official documents",
    )

    mother_name: Optional[PersonName] = Field(
        default=None,
        examples=["Sunita Mehta"],
        description="Mother's full name as on official documents",
    )

    date_of_birth: Optional[date] = Field(
        default=None,
        alias="dob",                          # also accept "dob" in JSON input
        serialization_alias="date_of_birth",  # always serialise as "date_of_birth"
        examples=["2003-05-14"],
        description="Date of birth; student must be at least 14 years old",
    )

    gender: Optional[GenderType] = Field(
        default=None,
        examples=[GenderType.MALE],
    )

    category: Optional[CategoryType] = Field(
        default=CategoryType.GENERAL,
        examples=[CategoryType.GENERAL],
        description="Reservation category for seat allocation",
    )

    blood_group: Optional[BloodGroupType] = Field(
        default=BloodGroupType.UNKNOWN,
        examples=[BloodGroupType.B_POS],
    )

    # ── Contact ───────────────────────────────────────────────────────────────
    email: Optional[EmailStr] = Field(
        default=None,
        examples=["arjun.mehta@student.edu"],
        description="Must be unique across all students",
    )

    phone: Optional[IndianMobile] = Field(
        default=None,
        alias="mobile",                  # accept "mobile" in JSON (DB column name)
        serialization_alias="phone",     # always output as "phone"
        examples=["9876500001"],
        description="10-digit Indian mobile number starting with 6–9",
    )

    alt_mobile: Optional[IndianMobile] = Field(
        default=None,
        examples=["9876500002"],
        description="Alternate contact number (optional)",
    )

    # ── Address ───────────────────────────────────────────────────────────────
    address: Optional[str] = Field(
        default=None,
        min_length=5,
        max_length=500,
        examples=["12 Rose Garden, Sector 22"],
        description="House / street / locality",
    )

    state: Optional[str] = Field(
        default=None,
        min_length=2,
        max_length=60,
        examples=["Punjab"],
    )

    district: Optional[str] = Field(
        default=None,
        min_length=2,
        max_length=60,
        examples=["Ludhiana"],
    )

    pincode: Optional[IndianPincode] = Field(
        default=None,
        examples=["141001"],
        description="6-digit Indian PIN code",
    )

    # ── Academic placement ────────────────────────────────────────────────────
    department_id: Optional[uuid.UUID] = Field(
        default=None,
        alias="dept_id",                      # accept "dept_id" (DB column name)
        serialization_alias="department_id",  # always output "department_id"
        examples=["a1000000-0000-0000-0000-000000000001"],
        description="FK → departments.id",
    )

    course_id: Optional[uuid.UUID] = Field(
        default=None,
        examples=["b1000000-0000-0000-0000-000000000001"],
        description="FK → courses.id",
    )

    batch_id: Optional[uuid.UUID] = Field(
        default=None,
        examples=["c1000000-0000-0000-0000-000000000001"],
        description="FK → batches.id — the admission cohort",
    )

    current_sem_id: Optional[uuid.UUID] = Field(
        default=None,
        examples=["d1000000-0000-0000-0000-000000000007"],
        description="FK → semesters.id — updated each semester",
    )

    admission_year: Optional[int] = Field(
        default=None,
        ge=2000,
        le=2100,
        examples=[2024],
        description="4-digit admission year; must be ≥ 2000",
    )

    # ── Optional extras ───────────────────────────────────────────────────────
    reg_number: Optional[str] = Field(
        default=None,
        max_length=40,
        examples=["UNIV/CS/2024/001"],
        description="University registration number — assigned after enrolment",
    )

    photo_path: Optional[str] = Field(
        default=None,
        max_length=500,
        description="Storage path to profile photograph",
    )

    # ─────────────────────────────────────────────────────────────────────────
    # Field-level validators
    # ─────────────────────────────────────────────────────────────────────────

    @field_validator("first_name", "last_name", "father_name", "mother_name", mode="before")
    @classmethod
    def normalise_name(cls, v: Any) -> Any:
        """
        Strip leading/trailing whitespace and collapse internal runs of
        multiple spaces to a single space.
        Applied before the type coercion so ``PersonName`` length checks
        see the cleaned value.

        "  Arjun  Mehta  " → "Arjun Mehta"
        """
        if isinstance(v, str):
            return re.sub(r"\s+", " ", v).strip()
        return v

    @field_validator("date_of_birth", mode="after")
    @classmethod
    def dob_minimum_age(cls, v: Optional[date]) -> Optional[date]:
        """
        Mirror of the DB constraint:
          dob <= CURRENT_DATE - INTERVAL '14 years'

        A student must be at least 14 years old on the day of validation.
        We use 14*365 days to avoid leap-year edge cases in simple subtraction.
        """
        if v is None:
            return v
        from datetime import date as _date
        age_days = (_date.today() - v).days
        if age_days < 14 * 365:
            raise ValueError("Student must be at least 14 years old")
        return v

    @field_validator("email", mode="before")
    @classmethod
    def lowercase_email(cls, v: Any) -> Any:
        """
        Normalise email to lowercase before EmailStr validation so that
        'Arjun@Student.EDU' and 'arjun@student.edu' are treated as the
        same address, consistent with the DB index on LOWER(email).
        """
        if isinstance(v, str):
            return v.strip().lower()
        return v

    @field_validator("address", "state", "district", mode="before")
    @classmethod
    def strip_text_fields(cls, v: Any) -> Any:
        """Strip leading/trailing whitespace from free-text address fields."""
        if isinstance(v, str):
            return v.strip()
        return v

    @field_validator("admission_year", mode="after")
    @classmethod
    def admission_year_not_future(cls, v: Optional[int]) -> Optional[int]:
        """
        Admission year must not exceed the current calendar year + 1
        (allow pre-registration for the next academic year).
        """
        if v is None:
            return v
        from datetime import date as _date
        max_year = _date.today().year + 1
        if v > max_year:
            raise ValueError(f"Admission year cannot exceed {max_year}")
        return v


# =============================================================================
# StudentCreate — POST /students
# =============================================================================

class StudentCreate(StudentBase):
    """
    Payload for creating a new student record.

    Required fields
    ───────────────
    All personally identifiable, contact, and academic-placement fields are
    required.  Generated fields (id, admission_number, roll_number,
    created_at, updated_at) must NOT be in the request — the service layer
    produces them.

    Optional fields
    ───────────────
    reg_number       — not yet assigned at admission time
    alt_mobile       — secondary contact
    blood_group      — defaults to "unknown" if not known
    category         — defaults to "general"
    current_sem_id   — set later when first semester starts
    photo_path       — uploaded separately via /students/{id}/documents
    """

    model_config = ConfigDict(
        populate_by_name=True,      # accept both alias and field name in input
        str_strip_whitespace=True,  # strip all string inputs automatically
        use_enum_values=True,       # store enum .value not the Enum instance
    )

    # ── Required personal ─────────────────────────────────────────────────────
    first_name: PersonName = Field(
        ...,
        examples=["Arjun"],
    )

    last_name: PersonName = Field(
        ...,
        examples=["Mehta"],
    )

    father_name: PersonName = Field(
        ...,
        examples=["Rajesh Mehta"],
    )

    mother_name: PersonName = Field(
        ...,
        examples=["Sunita Mehta"],
    )

    date_of_birth: date = Field(
        ...,
        alias="dob",
        serialization_alias="date_of_birth",
        examples=["2003-05-14"],
    )

    gender: GenderType = Field(
        ...,
        examples=[GenderType.MALE],
    )

    # ── Required contact ──────────────────────────────────────────────────────
    email: EmailStr = Field(
        ...,
        examples=["arjun.mehta@student.edu"],
    )

    phone: IndianMobile = Field(
        ...,
        alias="mobile",
        serialization_alias="phone",
        examples=["9876500001"],
    )

    # ── Required address ──────────────────────────────────────────────────────
    address: str = Field(
        ...,
        min_length=5,
        max_length=500,
        examples=["12 Rose Garden, Sector 22"],
    )

    state: str = Field(
        ...,
        min_length=2,
        max_length=60,
        examples=["Punjab"],
    )

    district: str = Field(
        ...,
        min_length=2,
        max_length=60,
        examples=["Ludhiana"],
    )

    pincode: IndianPincode = Field(
        ...,
        examples=["141001"],
    )

    # ── Required academic ─────────────────────────────────────────────────────
    department_id: uuid.UUID = Field(
        ...,
        alias="dept_id",
        serialization_alias="department_id",
        examples=["a1000000-0000-0000-0000-000000000001"],
    )

    course_id: uuid.UUID = Field(
        ...,
        examples=["b1000000-0000-0000-0000-000000000001"],
    )

    batch_id: uuid.UUID = Field(
        ...,
        examples=["c1000000-0000-0000-0000-000000000001"],
    )

    admission_year: int = Field(
        ...,
        ge=2000,
        examples=[2024],
    )

    # ── Optional — set to defaults ────────────────────────────────────────────
    category: CategoryType                = CategoryType.GENERAL
    blood_group: BloodGroupType           = BloodGroupType.UNKNOWN
    alt_mobile: Optional[IndianMobile]    = None
    reg_number: Optional[str]             = Field(default=None, max_length=40)
    current_sem_id: Optional[uuid.UUID]   = None
    photo_path: Optional[str]             = Field(default=None, max_length=500)

    # ─────────────────────────────────────────────────────────────────────────
    # Model-level validators
    # ─────────────────────────────────────────────────────────────────────────

    @model_validator(mode="after")
    def phone_ne_alt_mobile(self) -> "StudentCreate":
        """Primary and alternate mobile numbers must be different."""
        if self.phone and self.alt_mobile and self.phone == self.alt_mobile:
            raise ValueError(
                "alt_mobile must be different from the primary phone number"
            )
        return self

    @model_validator(mode="after")
    def admission_year_consistent_with_dob(self) -> "StudentCreate":
        """
        Basic sanity check: admission year must be after the student's
        birth year.  Allows same year (extremely unlikely, but not impossible
        for very early-admission systems).
        """
        if self.date_of_birth and self.admission_year:
            if self.admission_year < self.date_of_birth.year:
                raise ValueError(
                    "admission_year cannot be before the student's birth year"
                )
        return self

    # ─────────────────────────────────────────────────────────────────────────
    # Computed property: full_name (for the service layer)
    # ─────────────────────────────────────────────────────────────────────────

    @computed_field  # type: ignore[prop-decorator]
    @property
    def full_name(self) -> str:
        """
        Combine first_name and last_name into the single full_name value
        that the ``students`` table stores.  The service layer uses this
        when constructing the ORM Student instance.
        """
        return f"{self.first_name} {self.last_name}".strip()


# =============================================================================
# StudentUpdate — PUT /students/{id}
# =============================================================================

class StudentUpdate(StudentBase):
    """
    Payload for updating an existing student record.

    Rules
    ─────
    - Every field is Optional — send only the fields you want to change.
    - ``admission_number``, ``roll_number``, ``id``, and timestamps are
      immutable and therefore absent from this schema entirely.
    - ``status`` is NOT in this schema; use PATCH /students/{id}/status
      for lifecycle transitions so they can be audited separately.
    - If either ``first_name`` or ``last_name`` is supplied, both must be
      supplied (validated below) so ``full_name`` remains well-formed.

    Example valid payload (partial update — only address changed):
        { "address": "99 New Street", "state": "Delhi", "pincode": "110001",
          "district": "Central Delhi" }

    Example valid payload (name change — both parts required):
        { "first_name": "Rajesh", "last_name": "Sharma" }
    """

    model_config = ConfigDict(
        populate_by_name=True,
        str_strip_whitespace=True,
        use_enum_values=True,
    )

    # Re-declare fields as explicitly Optional (overrides StudentBase defaults)
    first_name:     Optional[PersonName]      = None
    last_name:      Optional[PersonName]      = None
    father_name:    Optional[PersonName]      = None
    mother_name:    Optional[PersonName]      = None
    date_of_birth:  Optional[date]            = Field(
                        default=None,
                        alias="dob",
                        serialization_alias="date_of_birth",
                    )
    gender:         Optional[GenderType]      = None
    category:       Optional[CategoryType]    = None
    blood_group:    Optional[BloodGroupType]  = None

    email:          Optional[EmailStr]        = None
    phone:          Optional[IndianMobile]    = Field(
                        default=None,
                        alias="mobile",
                        serialization_alias="phone",
                    )
    alt_mobile:     Optional[IndianMobile]    = None

    address:        Optional[str]             = Field(default=None, min_length=5, max_length=500)
    state:          Optional[str]             = Field(default=None, min_length=2, max_length=60)
    district:       Optional[str]             = Field(default=None, min_length=2, max_length=60)
    pincode:        Optional[IndianPincode]   = None

    department_id:  Optional[uuid.UUID]       = Field(
                        default=None,
                        alias="dept_id",
                        serialization_alias="department_id",
                    )
    course_id:      Optional[uuid.UUID]       = None
    batch_id:       Optional[uuid.UUID]       = None
    current_sem_id: Optional[uuid.UUID]       = None
    admission_year: Optional[int]             = Field(default=None, ge=2000)
    reg_number:     Optional[str]             = Field(default=None, max_length=40)
    photo_path:     Optional[str]             = Field(default=None, max_length=500)

    # ─────────────────────────────────────────────────────────────────────────
    # Model-level validators
    # ─────────────────────────────────────────────────────────────────────────

    @model_validator(mode="after")
    def name_parts_must_be_paired(self) -> "StudentUpdate":
        """
        If either first_name or last_name is provided, the other must also
        be provided so full_name remains a complete value in the database.

        Valid:   { "first_name": "Rajesh", "last_name": "Kumar" }
        Invalid: { "first_name": "Rajesh" }   ← last_name missing
        """
        has_first = self.first_name is not None
        has_last  = self.last_name  is not None
        if has_first ^ has_last:       # XOR: one provided but not both
            missing = "last_name" if has_first else "first_name"
            raise ValueError(
                f"When updating a name, both first_name and last_name are required. "
                f"Missing: {missing!r}"
            )
        return self

    @model_validator(mode="after")
    def phone_ne_alt_mobile(self) -> "StudentUpdate":
        """Phone and alt_mobile must differ when both are supplied."""
        if self.phone and self.alt_mobile and self.phone == self.alt_mobile:
            raise ValueError(
                "alt_mobile must be different from the primary phone number"
            )
        return self

    @model_validator(mode="after")
    def at_least_one_field_set(self) -> "StudentUpdate":
        """
        Reject an entirely empty PATCH/PUT body — it would produce a
        no-op UPDATE and is almost always a client-side bug.
        """
        all_fields = self.model_fields.keys()
        any_set = any(
            getattr(self, f) is not None for f in all_fields
        )
        if not any_set:
            raise ValueError(
                "Update payload must contain at least one field to change"
            )
        return self

    # ── Computed full_name (service helper) ───────────────────────────────────

    def to_full_name(self) -> Optional[str]:
        """
        Return the combined full_name string if both name parts were
        supplied, or None if this update does not change the name.
        Used by the service layer before writing to the ORM model.
        """
        if self.first_name and self.last_name:
            return f"{self.first_name} {self.last_name}".strip()
        return None


# =============================================================================
# StatusUpdate — PATCH /students/{id}/status
# =============================================================================

class StudentStatusUpdate(BaseModel):
    """
    Dedicated schema for status transitions.
    Separated from StudentUpdate so transitions are audited independently.

    Allowed transitions (enforced in the service layer, not here):
      active    → suspended | detained | passout | cancelled
      suspended → active | cancelled
      detained  → active
    """

    model_config = ConfigDict(use_enum_values=True)

    status: StudentStatus = Field(
        ...,
        examples=[StudentStatus.SUSPENDED],
        description="New student status",
    )

    reason: Optional[str] = Field(
        default=None,
        max_length=500,
        examples=["Semester fee not paid after grace period"],
        description="Mandatory reason for suspension / detention / cancellation",
    )

    @model_validator(mode="after")
    def reason_required_for_adverse_actions(self) -> "StudentStatusUpdate":
        """
        A reason string is mandatory when changing status to anything other
        than 'active' so the audit log is always meaningful.
        """
        adverse = {
            StudentStatus.SUSPENDED,
            StudentStatus.DETAINED,
            StudentStatus.CANCELLED,
        }
        # Use .value comparison because use_enum_values=True may already
        # convert the field to a string by the time this runs
        status_val = (
            self.status.value
            if isinstance(self.status, StudentStatus)
            else self.status
        )
        is_adverse = status_val in {s.value for s in adverse}
        if is_adverse and not self.reason:
            raise ValueError(
                f"A reason is required when setting status to '{status_val}'"
            )
        return self


# =============================================================================
# StudentResponse — returned by GET, POST, PUT endpoints
# =============================================================================

class StudentResponse(BaseModel):
    """
    Full student representation returned by the API.

    ``from_attributes=True`` allows constructing this directly from a
    SQLAlchemy ORM instance:
        student_orm = await db.get(Student, student_id)
        return StudentResponse.model_validate(student_orm)

    Computed fields
    ───────────────
    full_name   — joined first + last name (convenience for display)
    age         — integer years derived from date_of_birth
    is_active   — bool shortcut for status == "active"
    """

    model_config = ConfigDict(
        from_attributes=True,        # read from ORM instances
        populate_by_name=True,
        use_enum_values=True,
        json_encoders={
            uuid.UUID: str,          # serialize UUIDs as plain strings
            datetime:  lambda dt: dt.isoformat(),
            date:      lambda d:  d.isoformat(),
        },
    )

    # ── Identifiers ───────────────────────────────────────────────────────────
    id: uuid.UUID = Field(
        ...,
        description="Surrogate primary key",
    )

    admission_number: str = Field(
        ...,
        examples=["ADM-2024-CS-001"],
    )

    roll_number: str = Field(
        ...,
        examples=["CS24001"],
    )

    reg_number: Optional[str] = Field(
        default=None,
        examples=["UNIV/CS/2024/001"],
    )

    # ── Personal ──────────────────────────────────────────────────────────────
    first_name: str = Field(
        ...,
        examples=["Arjun"],
        description="Derived from full_name (first word)",
    )

    last_name: str = Field(
        ...,
        examples=["Mehta"],
        description="Derived from full_name (remainder after first space)",
)

    full_name: str = Field(
        ...,
        examples=["Arjun Mehta"],
    )

    father_name: str = Field(..., examples=["Rajesh Mehta"])
    mother_name: str = Field(..., examples=["Sunita Mehta"])

    date_of_birth: date = Field(
        ...,
        validation_alias=AliasChoices("date_of_birth", "dob"),
        examples=["2003-05-14"],
    )

    gender: GenderType
    category: CategoryType
    blood_group: BloodGroupType

    # ── Contact ───────────────────────────────────────────────────────────────
    email: EmailStr

    phone: str = Field(
        ...,
        validation_alias=AliasChoices("phone", "mobile"),
        examples=["9876500001"],
    )

    alt_mobile: Optional[str] = None

    # ── Address ───────────────────────────────────────────────────────────────
    address:  str
    state:    str
    district: str
    pincode:  str

    # ── Academic placement ────────────────────────────────────────────────────
    department_id: uuid.UUID = Field(
        ...,
        validation_alias=AliasChoices("department_id", "dept_id"),
    )

    course_id:      uuid.UUID
    batch_id:       uuid.UUID
    current_sem_id: Optional[uuid.UUID] = None
    admission_year: int

    # ── Status / media ────────────────────────────────────────────────────────
    status:     StudentStatus
    photo_path: Optional[str] = None

    # ── Audit ─────────────────────────────────────────────────────────────────
    created_by: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    # ─────────────────────────────────────────────────────────────────────────
    # Computed fields — derived at serialisation time, not stored in the DB
    # ─────────────────────────────────────────────────────────────────────────

    @computed_field  # type: ignore[prop-decorator]
    @property
    def age(self) -> int:
        """
        Current age in whole years calculated from ``date_of_birth``.

        Uses the calendar subtraction method so the birthday month and day
        are respected — a student born on 2003-12-31 is not yet 21 on
        2024-12-30.
        """
        today = date.today()
        dob   = self.date_of_birth
        years = today.year - dob.year
        # Subtract 1 if this year's birthday hasn't occurred yet
        if (today.month, today.day) < (dob.month, dob.day):
            years -= 1
        return max(years, 0)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def is_active(self) -> bool:
        """True when status is 'active'."""
        val = self.status.value if isinstance(self.status, StudentStatus) else self.status
        return val == StudentStatus.ACTIVE.value


# =============================================================================
# StudentListResponse — thin projection for paginated list endpoints
# =============================================================================

class StudentListResponse(BaseModel):
    """
    Lightweight schema for paginated list endpoints
    (GET /students?page=1&limit=20).

    Omits heavy fields (address detail, audit fields) to keep the payload
    small.  The frontend fetches the full StudentResponse only when a user
    opens an individual profile.
    """

    model_config = ConfigDict(
        from_attributes=True,
        use_enum_values=True,
        json_encoders={uuid.UUID: str},
    )

    id:               uuid.UUID
    admission_number: str
    roll_number:      str

    first_name: str
    last_name:  str
    full_name:  str

    email: EmailStr

    phone: str = Field(
        ...,
        validation_alias=AliasChoices("phone", "mobile"),
    )

    department_id: uuid.UUID = Field(
        ...,
        validation_alias=AliasChoices("department_id", "dept_id"),
    )

    batch_id:       uuid.UUID
    admission_year: int

    gender:   GenderType
    category: CategoryType
    status:   StudentStatus

    photo_path: Optional[str] = None
    created_at: datetime

    @computed_field  # type: ignore[prop-decorator]
    @property
    def is_active(self) -> bool:
        val = self.status.value if isinstance(self.status, StudentStatus) else self.status
        return val == StudentStatus.ACTIVE.value


# =============================================================================
# SearchParams — query parameters for GET /students
# =============================================================================

class StudentSearchParams(BaseModel):
    """
    Validated query-parameter schema for the student listing endpoint.
    FastAPI injects this via  ``params: StudentSearchParams = Depends()``.

    All fields are optional — omitting all returns the full (paginated) list.
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    # Free-text search — matched against full_name using the GIN trigram index
    search: Optional[str] = Field(
        default=None,
        min_length=2,
        max_length=100,
        description="Search by name, roll number, or admission number",
        examples=["Arjun"],
    )

    # Filter dimensions
    department_id:  Optional[uuid.UUID]   = None
    batch_id:       Optional[uuid.UUID]   = None
    course_id:      Optional[uuid.UUID]   = None
    status:         Optional[StudentStatus] = None
    gender:         Optional[GenderType]  = None
    category:       Optional[CategoryType] = None
    admission_year: Optional[int]         = Field(default=None, ge=2000)

    # Pagination
    page:  int = Field(default=1,  ge=1,   le=10_000, description="1-based page number")
    limit: int = Field(default=20, ge=1,   le=200,    description="Rows per page (max 200)")

    # Sorting
    order_by: str = Field(
        default="created_at",
        description="Column to sort by",
        examples=["full_name", "admission_number", "created_at"],
    )
    order_dir: str = Field(
        default="desc",
        pattern=r"^(asc|desc)$",
        description="Sort direction: 'asc' or 'desc'",
    )

    @field_validator("order_by")
    @classmethod
    def order_by_must_be_allowed(cls, v: str) -> str:
        """
        Whitelist of sortable columns — prevents SQL injection via the
        order_by parameter.  The service layer will reject any value not
        in this set, but validating here gives a clearer error message.
        """
        allowed = {
            "full_name",
            "admission_number",
            "roll_number",
            "email",
            "admission_year",
            "created_at",
            "updated_at",
            "status",
        }
        if v not in allowed:
            raise ValueError(
                f"order_by must be one of: {', '.join(sorted(allowed))}"
            )
        return v

    @property
    def offset(self) -> int:
        """SQL OFFSET derived from page and limit."""
        return (self.page - 1) * self.limit