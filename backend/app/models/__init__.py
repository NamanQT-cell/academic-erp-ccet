"""
app/models/__init__.py
~~~~~~~~~~~~~~~~~~~~~~
Central import point for every SQLAlchemy ORM model.

WHY THIS FILE IS CRITICAL
──────────────────────────
SQLAlchemy resolves relationship("ClassName") string references by scanning
its **declarative registry** — the internal dict that maps class name strings
to the actual mapped class objects.

A class only enters the registry at the moment its module is imported.
If a model file is never imported, its class is invisible to the registry
and any relationship that references it will raise:

    sqlalchemy.exc.InvalidRequestError:
        When initializing mapper Mapper[Student(students)],
        expression 'Department' failed to locate a name ('Department').

Importing all model modules here guarantees the registry is fully populated
before the first mapper is initialised, regardless of which part of the
application triggers the first ORM access.

IMPORT ORDER
────────────
Always import parent tables before child tables so that ForeignKey targets
are already registered when SQLAlchemy processes the child's FK columns:

  1. academic  (departments → courses → batches → semesters)  — no FK deps
  2. document  (student_documents → students)                  — depends on student
  3. student   (students → departments, batches, semesters)    — depends on academic

SQLAlchemy handles circular back-references between student ↔ academic
through the string-based relationship() resolution — the order only matters
for FK column resolution, not for relationship back_populates.

USAGE IN APPLICATION CODE
──────────────────────────
Any module that needs ORM models should import directly from the model file:

    from app.models.student  import Student
    from app.models.academic import Department, Batch, Semester, Course
    from app.models.document import StudentDocument

This __init__.py is the bootstrap mechanism, not a convenience re-export.
"""

# 1. Academic structure — no foreign-key dependencies on other model files
from app.models.academic import (  # noqa: F401
    Batch,
    Course,
    Department,
    Semester,
)

# 2. Document — depends on students table (FK), but Student class resolved
#    via string in relationship(); file import order is fine here
from app.models.document import (  # noqa: F401
    DocumentType,
    StudentDocument,
)
# 4. Fee models
from app.models.fee import (  # noqa: F401
    FeeCategory,
    FeeStructure,
    FeeLedger,
    FeePayment,
    FeeStatus,
    PaymentMode,
)

# 3. Student — back-references Department, Batch, Semester, StudentDocument;
#    all are already in the registry from the imports above
from app.models.student import (   # noqa: F401
    BloodGroupType,
    CategoryType,
    GenderType,
    Student,
    StudentStatus,
)
# 5. Attendance models
from app.models.attendance import (  # noqa: F401
    AttendanceRecord,
    AttendanceImport,
    AttendanceStatus,
    ImportTaskStatus,
)
# 6. Faculty & Course models
from app.models.faculty import (  # noqa: F401
    Faculty,
    Subject,
    FacultySubjectAssignment,
    FacultyDesignation,
    SubjectType,
)

# 7. Timetable models
from app.models.timetable import (  # noqa: F401
    Classroom,
    Timetable,
    DayOfWeek,
    RoomType,
)
# 8. Alumni models
from app.models.alumni import (  # noqa: F401
    PassoutRecord,
    Alumni,
)

__all__ = [
    # Academic
    "Department",
    "Course",
    "Batch",
    "Semester",
    # Documents
    "StudentDocument",
    "DocumentType",
    # Students
    "Student",
    "StudentStatus",
    "GenderType",
    "CategoryType",
    "BloodGroupType",
    # Fee
    "FeeCategory",
    "FeeStructure",
    "FeeLedger",
    "FeePayment",
    "FeeStatus",
    "PaymentMode",
    # Attendance
    "AttendanceRecord",
    "AttendanceImport",
    "AttendanceStatus",
    "ImportTaskStatus",
    # Faculty
    "Faculty",
    "Subject",
    "FacultySubjectAssignment",
    "FacultyDesignation",
    "SubjectType",
    # Timetable
    "Classroom",
    "Timetable",
    "DayOfWeek",
    "RoomType",
    # Alumni
    "PassoutRecord",
    "Alumni",
]