-- =============================================================================
-- ACADEMIC ERP SYSTEM — Complete Database Schema v2.1
-- Dialect  : PostgreSQL 15+
-- Modules  : Student Admission · Fee Management · Attendance · Result Processing
--            Timetable · Faculty & Course Management · Alumni & Passout
-- Changes  : v2.1 — Removed course_outcomes, co_po_mapping tables and v_co_po_matrix
--                    view (college is NBA accredited, these are not needed).
--                    Roll number format changed to CO{YY}{SEQ:03d} — e.g. CO24339.
--                    CO prefix is fixed for all departments. Sequence resets each year.
--                    Departments updated: CSE, ECE, MECH, CIVIL (no MBA).
-- Run with : psql -U erp_user -d academic_erp -f schema_v2.sql
-- =============================================================================

-- ---------------------------------------------------------------------------
-- Extensions
-- ---------------------------------------------------------------------------
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";   -- uuid_generate_v4()
CREATE EXTENSION IF NOT EXISTS "pg_trgm";     -- GIN trigram index for ILIKE search
CREATE EXTENSION IF NOT EXISTS "btree_gist";  -- GiST on btree types (time overlap)


-- =============================================================================
-- ENUM TYPES
-- =============================================================================

-- Student lifecycle
CREATE TYPE student_status AS ENUM (
    'active', 'suspended', 'detained', 'passout', 'alumni', 'cancelled'
);

CREATE TYPE gender_type AS ENUM ('male', 'female', 'other');

CREATE TYPE category_type AS ENUM (
    'general', 'obc', 'sc', 'st', 'ews', 'other'
);

CREATE TYPE blood_group_type AS ENUM (
    'A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-', 'unknown'
);

-- Documents
CREATE TYPE document_type AS ENUM (
    'aadhaar',
    'tenth_marksheet',
    'twelfth_marksheet',
    'migration_certificate',
    'character_certificate',
    'photograph',
    'other'
);

-- Fee
CREATE TYPE fee_status AS ENUM (
    'unpaid', 'partial', 'paid', 'overdue', 'waived'
);

CREATE TYPE payment_mode AS ENUM (
    'cash', 'online', 'demand_draft', 'cheque', 'neft', 'upi'
);

-- Attendance
CREATE TYPE attendance_status AS ENUM (
    'present', 'absent', 'leave', 'medical_leave'
);

-- Timetable
CREATE TYPE day_of_week AS ENUM (
    'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday'
);

CREATE TYPE room_type AS ENUM (
    'lecture_hall', 'lab', 'seminar_hall', 'tutorial_room'
);

-- Courses / Degrees
CREATE TYPE degree_type AS ENUM (
    'b.tech', 'b.sc', 'b.com', 'b.a',
    'm.tech', 'm.sc', 'm.com', 'm.a',
    'mba', 'mca', 'bca', 'diploma', 'phd'
);

-- Subjects
CREATE TYPE subject_type AS ENUM (
    'theory', 'lab', 'project', 'seminar', 'elective'
);

-- Faculty
CREATE TYPE faculty_designation AS ENUM (
    'professor',
    'associate_professor',
    'assistant_professor',
    'lecturer',
    'lab_instructor',
    'hod'
);

-- Results / Marks
CREATE TYPE grade_letter AS ENUM (
    'O', 'A+', 'A', 'B+', 'B', 'C', 'P', 'F', 'Ab'
    -- O=Outstanding, Ab=Absent/withheld
);

-- Background task tracking (Celery PDF / CSV jobs)
CREATE TYPE task_status AS ENUM (
    'pending', 'processing', 'success', 'failed'
);


-- =============================================================================
-- SECTION 1 — ACADEMIC BACKBONE
-- Hierarchy: departments → courses → batches → semesters
-- Every module below hangs off one of these four tables.
-- =============================================================================

-- ---------------------------------------------------------------------------
-- 1.1  departments
-- ---------------------------------------------------------------------------
CREATE TABLE departments (
    id               UUID         PRIMARY KEY DEFAULT uuid_generate_v4(),
    dept_code        VARCHAR(10)  NOT NULL,
    dept_name        VARCHAR(120) NOT NULL,
    hod_name         VARCHAR(100),
    hod_email        VARCHAR(150),
    hod_mobile       VARCHAR(15),
    established_year SMALLINT,
    is_active        BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at       TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_dept_code        UNIQUE (dept_code),
    CONSTRAINT uq_dept_name        UNIQUE (dept_name),
    CONSTRAINT chk_dept_code_upper CHECK  (dept_code = UPPER(dept_code)),
    CONSTRAINT chk_est_year        CHECK  (
        established_year IS NULL OR
        (established_year >= 1800 AND established_year <= EXTRACT(YEAR FROM NOW()))
    )
);

COMMENT ON TABLE  departments          IS 'Academic departments within the college';
COMMENT ON COLUMN departments.dept_code IS 'Short uppercase code e.g. CSE, ECE, MECH, CIVIL';


-- ---------------------------------------------------------------------------
-- 1.2  courses
-- ---------------------------------------------------------------------------
CREATE TABLE courses (
    id              UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
    dept_id         UUID        NOT NULL REFERENCES departments(id) ON DELETE RESTRICT,
    course_code     VARCHAR(20) NOT NULL,
    course_name     VARCHAR(200) NOT NULL,
    degree_type     degree_type NOT NULL,
    duration_years  SMALLINT    NOT NULL,
    total_semesters SMALLINT    NOT NULL,
    is_active       BOOLEAN     NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_course_code      UNIQUE (course_code),
    CONSTRAINT chk_duration_years  CHECK  (duration_years  BETWEEN 1 AND 7),
    CONSTRAINT chk_total_semesters CHECK  (total_semesters BETWEEN 1 AND 14),
    CONSTRAINT chk_sem_vs_years    CHECK  (total_semesters = duration_years * 2)
);

COMMENT ON COLUMN courses.total_semesters
    IS 'Must equal duration_years × 2 (two semesters per year)';


-- ---------------------------------------------------------------------------
-- 1.3  batches
-- ---------------------------------------------------------------------------
CREATE TABLE batches (
    id             UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
    course_id      UUID        NOT NULL REFERENCES courses(id)     ON DELETE RESTRICT,
    dept_id        UUID        NOT NULL REFERENCES departments(id)  ON DELETE RESTRICT,
    batch_name     VARCHAR(50) NOT NULL,
    admission_year SMALLINT    NOT NULL,
    passout_year   SMALLINT    NOT NULL,
    max_intake     SMALLINT    NOT NULL DEFAULT 60,
    is_active      BOOLEAN     NOT NULL DEFAULT TRUE,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_batch_name               UNIQUE (batch_name),
    CONSTRAINT chk_passout_after_admission CHECK  (passout_year > admission_year),
    CONSTRAINT chk_batch_adm_year          CHECK  (admission_year >= 2000),
    CONSTRAINT chk_max_intake              CHECK  (max_intake BETWEEN 1 AND 500)
);

COMMENT ON COLUMN batches.batch_name IS 'e.g. CS-2021-25';


-- ---------------------------------------------------------------------------
-- 1.4  semesters
-- ---------------------------------------------------------------------------
CREATE TABLE semesters (
    id              UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
    batch_id        UUID        NOT NULL REFERENCES batches(id) ON DELETE RESTRICT,
    semester_number SMALLINT    NOT NULL,
    academic_year   SMALLINT    NOT NULL,
    start_date      DATE,
    end_date        DATE,
    is_current      BOOLEAN     NOT NULL DEFAULT FALSE,
    is_locked       BOOLEAN     NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_batch_semester   UNIQUE (batch_id, semester_number),
    CONSTRAINT chk_semester_number CHECK  (semester_number BETWEEN 1 AND 14),
    CONSTRAINT chk_sem_dates       CHECK  (
        end_date IS NULL OR start_date IS NULL OR end_date > start_date
    )
);

-- Only one semester per batch may be current at a time
CREATE UNIQUE INDEX uq_one_current_per_batch
    ON semesters (batch_id)
    WHERE is_current = TRUE;

COMMENT ON COLUMN semesters.is_locked
    IS 'Set TRUE after result declaration; blocks further attendance/marks edits';


-- =============================================================================
-- SECTION 2 — FACULTY & COURSE MANAGEMENT
-- Module: faculty profiles, subject catalogue, course assignments, CO-PO hooks
-- =============================================================================

-- ---------------------------------------------------------------------------
-- 2.1  faculty
-- ---------------------------------------------------------------------------
CREATE TABLE faculty (
    id               UUID                PRIMARY KEY DEFAULT uuid_generate_v4(),
    dept_id          UUID                NOT NULL REFERENCES departments(id) ON DELETE RESTRICT,
    faculty_code     VARCHAR(20)         NOT NULL,
    full_name        VARCHAR(150)        NOT NULL,
    designation      faculty_designation NOT NULL DEFAULT 'assistant_professor',
    specialisation   VARCHAR(200),
    email            VARCHAR(150)        NOT NULL,
    mobile           VARCHAR(15),
    joining_date     DATE,
    max_weekly_hours SMALLINT            NOT NULL DEFAULT 18,
    is_active        BOOLEAN             NOT NULL DEFAULT TRUE,
    photo_path       VARCHAR(500),
    created_at       TIMESTAMPTZ         NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ         NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_faculty_code    UNIQUE (faculty_code),
    CONSTRAINT uq_faculty_email   UNIQUE (email),
    CONSTRAINT chk_faculty_mobile CHECK  (
        mobile IS NULL OR mobile ~ '^[6-9][0-9]{9}$'
    ),
    CONSTRAINT chk_max_weekly_hours CHECK (max_weekly_hours BETWEEN 1 AND 40)
);

CREATE INDEX idx_faculty_dept ON faculty (dept_id);

COMMENT ON COLUMN faculty.faculty_code
    IS 'Short unique code e.g. FAC-CS-01; used in timetable display';
COMMENT ON COLUMN faculty.max_weekly_hours
    IS 'Workload cap; compared against SUM of timetable slot hours per week';


-- ---------------------------------------------------------------------------
-- 2.2  subjects  (the course curriculum catalogue)
-- ---------------------------------------------------------------------------
CREATE TABLE subjects (
    id              UUID         PRIMARY KEY DEFAULT uuid_generate_v4(),
    course_id       UUID         NOT NULL REFERENCES courses(id) ON DELETE RESTRICT,
    subject_code    VARCHAR(20)  NOT NULL,
    subject_name    VARCHAR(150) NOT NULL,
    semester_number SMALLINT     NOT NULL,
    credits         SMALLINT     NOT NULL DEFAULT 3,
    subject_type    subject_type NOT NULL DEFAULT 'theory',
    max_internal    NUMERIC(5,2) NOT NULL DEFAULT 30,
    max_external    NUMERIC(5,2) NOT NULL DEFAULT 70,
    max_total       NUMERIC(5,2) GENERATED ALWAYS AS (max_internal + max_external) STORED,
    pass_marks      NUMERIC(5,2) NOT NULL DEFAULT 40,
    is_active       BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_subject_code      UNIQUE (subject_code),
    CONSTRAINT chk_subject_credits  CHECK  (credits BETWEEN 1 AND 6),
    CONSTRAINT chk_subject_sem_num  CHECK  (semester_number BETWEEN 1 AND 14),
    CONSTRAINT chk_max_internal     CHECK  (max_internal >= 0),
    CONSTRAINT chk_max_external     CHECK  (max_external >= 0),
    CONSTRAINT chk_pass_marks       CHECK  (pass_marks > 0)
);

CREATE INDEX idx_subjects_course   ON subjects (course_id);
CREATE INDEX idx_subjects_semester ON subjects (course_id, semester_number);

COMMENT ON COLUMN subjects.max_total
    IS 'Generated column: max_internal + max_external';


-- ---------------------------------------------------------------------------
-- 2.3  faculty_subject_assignments
--      Many-to-many: one faculty teaches one subject for one semester/batch.
-- ---------------------------------------------------------------------------
CREATE TABLE faculty_subject_assignments (
    id          UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
    faculty_id  UUID        NOT NULL REFERENCES faculty(id)   ON DELETE RESTRICT,
    subject_id  UUID        NOT NULL REFERENCES subjects(id)  ON DELETE RESTRICT,
    semester_id UUID        NOT NULL REFERENCES semesters(id) ON DELETE RESTRICT,
    batch_id    UUID        NOT NULL REFERENCES batches(id)   ON DELETE RESTRICT,
    assigned_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    -- One faculty per subject per sem/batch combination
    CONSTRAINT uq_subject_assignment UNIQUE (subject_id, semester_id, batch_id)
);

CREATE INDEX idx_fsa_faculty  ON faculty_subject_assignments (faculty_id);
CREATE INDEX idx_fsa_subject  ON faculty_subject_assignments (subject_id);
CREATE INDEX idx_fsa_semester ON faculty_subject_assignments (semester_id);

COMMENT ON TABLE faculty_subject_assignments
    IS 'Assigns one faculty member to teach a subject for a given batch+semester';


-- ---------------------------------------------------------------------------
-- 2.4  faculty_subject_assignments end — CO-PO tables removed (NBA accredited)
-- ---------------------------------------------------------------------------


-- =============================================================================
-- SECTION 3 — STUDENT ADMISSION & PROFILE MANAGEMENT
-- Module: data entry, profile management, document upload, roll number generation
-- =============================================================================

-- ---------------------------------------------------------------------------
-- 3.1  sequences  (atomic counter for admission/roll number generation)
-- ---------------------------------------------------------------------------
CREATE TABLE sequences (
    id           UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
    sequence_key VARCHAR(80) NOT NULL,
    last_value   INT         NOT NULL DEFAULT 0,
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_sequence_key UNIQUE (sequence_key)
);

COMMENT ON TABLE sequences
    IS 'Monotonic counters for roll_number and admission_number generation. '
       'Always lock the row with SELECT FOR UPDATE before incrementing. '
       'Roll number key format: roll-CO-{YY}  e.g. roll-CO-24. '
       'Generates: CO{YY}{last_value:03d}  e.g. CO24001, CO24339. '
       'Resets to 0 at the start of each new admission year. '
       'Admission number key format: admission-{DEPT}-{YEAR}  e.g. admission-CSE-2024.';


-- ---------------------------------------------------------------------------
-- 3.2  students
-- ---------------------------------------------------------------------------
CREATE TABLE students (
    id               UUID            PRIMARY KEY DEFAULT uuid_generate_v4(),

    -- Generated identifiers
    admission_number VARCHAR(30)     NOT NULL,
    roll_number      VARCHAR(20)     NOT NULL,
    reg_number       VARCHAR(40),

    -- Personal
    full_name        VARCHAR(150)    NOT NULL,
    father_name      VARCHAR(150)    NOT NULL,
    mother_name      VARCHAR(150)    NOT NULL,
    dob              DATE            NOT NULL,
    gender           gender_type     NOT NULL,
    category         category_type   NOT NULL DEFAULT 'general',
    blood_group      blood_group_type NOT NULL DEFAULT 'unknown',

    -- Contact
    mobile           VARCHAR(15)     NOT NULL,
    email            VARCHAR(150)    NOT NULL,
    alt_mobile       VARCHAR(15),

    -- Address
    address          TEXT            NOT NULL,
    state            VARCHAR(60)     NOT NULL,
    district         VARCHAR(60)     NOT NULL,
    pincode          VARCHAR(10)     NOT NULL,

    -- Academic placement
    dept_id          UUID            NOT NULL REFERENCES departments(id) ON DELETE RESTRICT,
    course_id        UUID            NOT NULL REFERENCES courses(id)     ON DELETE RESTRICT,
    batch_id         UUID            NOT NULL REFERENCES batches(id)     ON DELETE RESTRICT,
    current_sem_id   UUID            REFERENCES semesters(id)            ON DELETE SET NULL,
    admission_year   SMALLINT        NOT NULL,

    -- Status & media
    status           student_status  NOT NULL DEFAULT 'active',
    photo_path       VARCHAR(500),
    is_deleted       BOOLEAN         NOT NULL DEFAULT FALSE,

    -- Audit
    created_by       VARCHAR(80),
    created_at       TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ     NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_admission_number UNIQUE (admission_number),
    CONSTRAINT uq_roll_number      UNIQUE (roll_number),
    CONSTRAINT uq_student_email    UNIQUE (email),
    CONSTRAINT chk_student_mobile  CHECK  (mobile ~ '^[6-9][0-9]{9}$'),
    CONSTRAINT chk_pincode         CHECK  (pincode ~ '^[1-9][0-9]{5}$'),
    CONSTRAINT chk_dob             CHECK  (dob <= CURRENT_DATE - INTERVAL '14 years'),
    CONSTRAINT chk_adm_year        CHECK  (admission_year >= 2000)
);

CREATE INDEX idx_students_name_trgm   ON students USING GIN (full_name gin_trgm_ops);
CREATE INDEX idx_students_dept        ON students (dept_id)        WHERE is_deleted = FALSE;
CREATE INDEX idx_students_batch       ON students (batch_id)       WHERE is_deleted = FALSE;
CREATE INDEX idx_students_status      ON students (status)         WHERE is_deleted = FALSE;
CREATE INDEX idx_students_mobile      ON students (mobile);
CREATE INDEX idx_students_email_lower ON students (LOWER(email));
CREATE INDEX idx_students_adm_year    ON students (admission_year);

COMMENT ON COLUMN students.admission_number
    IS 'Format: ADM-{YEAR}-{DEPT}-{SEQ:03d}  e.g. ADM-2024-CSE-001';
COMMENT ON COLUMN students.roll_number
    IS 'Format: CO{YY}{SEQ:03d} — CO is fixed prefix for all departments. '
       'YY = 2-digit admission year. SEQ resets to 001 each year. '
       'e.g. CO24001, CO24002 ... CO24339; next year CO25001, CO25002 ...';


-- ---------------------------------------------------------------------------
-- 3.3  student_documents
-- ---------------------------------------------------------------------------
CREATE TABLE student_documents (
    id            UUID          PRIMARY KEY DEFAULT uuid_generate_v4(),
    student_id    UUID          NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    doc_type      document_type NOT NULL,
    file_path     VARCHAR(500)  NOT NULL,
    original_name VARCHAR(255)  NOT NULL,
    file_size_kb  INT,
    mime_type     VARCHAR(80),
    is_verified   BOOLEAN       NOT NULL DEFAULT FALSE,
    verified_by   VARCHAR(80),
    verified_at   TIMESTAMPTZ,
    uploaded_at   TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    notes         TEXT,

    -- One row per document type per student
    CONSTRAINT uq_student_doc_type UNIQUE (student_id, doc_type)
);

CREATE INDEX idx_student_docs_student ON student_documents (student_id);
CREATE INDEX idx_student_docs_type    ON student_documents (doc_type);

COMMENT ON TABLE student_documents
    IS 'One row per document type per student. '
       'file_path points to object storage — binary content never stored in DB.';


-- =============================================================================
-- SECTION 4 — FEE MANAGEMENT
-- Module: fee structure config, payment recording, receipt PDF generation,
--         dues ledger
-- =============================================================================

-- ---------------------------------------------------------------------------
-- 4.1  fee_categories
-- ---------------------------------------------------------------------------
CREATE TABLE fee_categories (
    id            UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
    name          VARCHAR(100) NOT NULL,
    code          VARCHAR(20)  NOT NULL,
    description   TEXT,
    is_mandatory  BOOLEAN      NOT NULL DEFAULT TRUE,
    is_active     BOOLEAN      NOT NULL DEFAULT TRUE,
    display_order SMALLINT     NOT NULL DEFAULT 0,
    created_at    TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at    TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_fee_cat_code UNIQUE (code),
    CONSTRAINT uq_fee_cat_name UNIQUE (name),
    CONSTRAINT chk_fee_cat_code_upper CHECK (code = UPPER(code))
);

COMMENT ON TABLE fee_categories
    IS 'Master types of fees: TUITION, EXAM, LIBRARY, HOSTEL, TRANSPORT, MISC, DEV';


-- ---------------------------------------------------------------------------
-- 4.2  fee_structures  (how much is charged per category/course/semester)
-- ---------------------------------------------------------------------------
CREATE TABLE fee_structures (
    id            UUID          PRIMARY KEY DEFAULT uuid_generate_v4(),
    fee_cat_id    UUID          NOT NULL REFERENCES fee_categories(id) ON DELETE RESTRICT,
    course_id     UUID          NOT NULL REFERENCES courses(id)        ON DELETE RESTRICT,
    semester_id   UUID          NOT NULL REFERENCES semesters(id)      ON DELETE RESTRICT,
    academic_year SMALLINT      NOT NULL,
    amount        NUMERIC(10,2) NOT NULL,
    fine_per_day  NUMERIC(8,2)  NOT NULL DEFAULT 0.00,
    due_date      DATE          NOT NULL,
    is_active     BOOLEAN       NOT NULL DEFAULT TRUE,
    remarks       TEXT,
    created_by    VARCHAR(80),
    created_at    TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at    TIMESTAMPTZ   NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_fee_structure    UNIQUE (fee_cat_id, course_id, semester_id, academic_year),
    CONSTRAINT chk_amount_positive CHECK  (amount > 0),
    CONSTRAINT chk_fine_gte_zero   CHECK  (fine_per_day >= 0)
);

CREATE INDEX idx_fee_structure_course   ON fee_structures (course_id);
CREATE INDEX idx_fee_structure_semester ON fee_structures (semester_id);
CREATE INDEX idx_fee_structure_year     ON fee_structures (academic_year);

COMMENT ON COLUMN fee_structures.fine_per_day
    IS 'Applied per calendar day after due_date; 0 means no late fine';


-- ---------------------------------------------------------------------------
-- 4.3  fee_ledger  (per-student materialised obligation — one row per structure)
-- ---------------------------------------------------------------------------
CREATE TABLE fee_ledger (
    id                UUID          PRIMARY KEY DEFAULT uuid_generate_v4(),
    student_id        UUID          NOT NULL REFERENCES students(id)       ON DELETE RESTRICT,
    fee_structure_id  UUID          NOT NULL REFERENCES fee_structures(id) ON DELETE RESTRICT,
    amount_due        NUMERIC(10,2) NOT NULL,
    amount_paid       NUMERIC(10,2) NOT NULL DEFAULT 0.00,
    fine_amount       NUMERIC(8,2)  NOT NULL DEFAULT 0.00,
    waived_amount     NUMERIC(8,2)  NOT NULL DEFAULT 0.00,
    balance           NUMERIC(10,2) GENERATED ALWAYS AS
                          (amount_due + fine_amount - amount_paid - waived_amount) STORED,
    status            fee_status    NOT NULL DEFAULT 'unpaid',
    due_date          DATE          NOT NULL,
    waiver_reason     TEXT,
    waived_by         VARCHAR(80),
    created_at        TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at        TIMESTAMPTZ   NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_ledger_student_structure UNIQUE (student_id, fee_structure_id),
    CONSTRAINT chk_amount_due_pos  CHECK (amount_due   >  0),
    CONSTRAINT chk_amount_paid_gte CHECK (amount_paid  >= 0),
    CONSTRAINT chk_fine_gte        CHECK (fine_amount  >= 0),
    CONSTRAINT chk_waived_gte      CHECK (waived_amount >= 0),
    CONSTRAINT chk_paid_lte_due    CHECK (amount_paid  <= amount_due + fine_amount)
);

CREATE INDEX idx_fee_ledger_student  ON fee_ledger (student_id);
CREATE INDEX idx_fee_ledger_status   ON fee_ledger (status);
CREATE INDEX idx_fee_ledger_due_date ON fee_ledger (due_date)
    WHERE status IN ('unpaid', 'partial', 'overdue');

COMMENT ON COLUMN fee_ledger.balance
    IS 'Generated: amount_due + fine_amount - amount_paid - waived_amount';


-- ---------------------------------------------------------------------------
-- 4.4  fee_payments  (individual payment transactions against a ledger entry)
-- ---------------------------------------------------------------------------
CREATE TABLE fee_payments (
    id              UUID          PRIMARY KEY DEFAULT uuid_generate_v4(),
    ledger_id       UUID          NOT NULL REFERENCES fee_ledger(id) ON DELETE RESTRICT,
    amount          NUMERIC(10,2) NOT NULL,
    payment_mode    payment_mode  NOT NULL,
    transaction_ref VARCHAR(100),
    receipt_number  VARCHAR(40)   NOT NULL,
    bank_name       VARCHAR(100),
    cheque_number   VARCHAR(30),
    dd_number       VARCHAR(30),
    paid_at         TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    recorded_by     VARCHAR(80)   NOT NULL,
    is_reversed     BOOLEAN       NOT NULL DEFAULT FALSE,
    reversal_reason TEXT,
    reversed_at     TIMESTAMPTZ,
    reversed_by     VARCHAR(80),
    receipt_path    VARCHAR(500),   -- generated PDF stored in object storage
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_receipt_number   UNIQUE (receipt_number),
    CONSTRAINT chk_payment_amount  CHECK  (amount > 0),
    CONSTRAINT chk_cheque_number   CHECK  (payment_mode != 'cheque'       OR cheque_number IS NOT NULL),
    CONSTRAINT chk_dd_number       CHECK  (payment_mode != 'demand_draft' OR dd_number     IS NOT NULL)
);

CREATE INDEX idx_fee_payments_ledger  ON fee_payments (ledger_id);
CREATE INDEX idx_fee_payments_paid_at ON fee_payments (paid_at DESC);
CREATE INDEX idx_fee_payments_mode    ON fee_payments (payment_mode);

COMMENT ON COLUMN fee_payments.is_reversed
    IS 'Marks a payment as voided; the row is kept for audit — never deleted';
COMMENT ON COLUMN fee_payments.receipt_path
    IS 'Path to the Celery-generated PDF receipt in object storage';


-- =============================================================================
-- SECTION 5 — ATTENDANCE
-- Module: subject-wise daily marking, bulk CSV upload, absentee report generation
-- =============================================================================

-- ---------------------------------------------------------------------------
-- 5.1  attendance_records
-- ---------------------------------------------------------------------------
CREATE TABLE attendance_records (
    id                UUID              PRIMARY KEY DEFAULT uuid_generate_v4(),
    student_id        UUID              NOT NULL REFERENCES students(id)  ON DELETE CASCADE,
    semester_id       UUID              NOT NULL REFERENCES semesters(id) ON DELETE RESTRICT,
    subject_id        UUID              NOT NULL REFERENCES subjects(id)  ON DELETE RESTRICT,
    -- Real FK now that subjects is an owned table
    marked_by         UUID              NOT NULL REFERENCES faculty(id)   ON DELETE RESTRICT,
    -- Real FK now that faculty is an owned table
    attendance_date   DATE              NOT NULL,
    status            attendance_status NOT NULL,
    is_corrected      BOOLEAN           NOT NULL DEFAULT FALSE,
    correction_reason TEXT,
    corrected_by      UUID              REFERENCES faculty(id) ON DELETE SET NULL,
    corrected_at      TIMESTAMPTZ,
    created_at        TIMESTAMPTZ       NOT NULL DEFAULT NOW(),
    updated_at        TIMESTAMPTZ       NOT NULL DEFAULT NOW(),

    -- One record per student per subject per date
    CONSTRAINT uq_attendance_entry UNIQUE (student_id, subject_id, attendance_date)
);

CREATE INDEX idx_att_student_sem ON attendance_records (student_id, semester_id);
CREATE INDEX idx_att_subject     ON attendance_records (subject_id);
CREATE INDEX idx_att_date        ON attendance_records (attendance_date DESC);
CREATE INDEX idx_att_status      ON attendance_records (status);
CREATE INDEX idx_att_marked_by   ON attendance_records (marked_by);
-- For monthly aggregation queries
CREATE INDEX idx_att_month       ON attendance_records (
    semester_id,
    subject_id,
    EXTRACT(YEAR  FROM attendance_date),
    EXTRACT(MONTH FROM attendance_date)
);


-- ---------------------------------------------------------------------------
-- 5.2  attendance_imports  (Celery CSV bulk upload job tracker)
-- ---------------------------------------------------------------------------
CREATE TABLE attendance_imports (
    id             UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
    task_id        VARCHAR(100) NOT NULL,
    uploaded_by    UUID         NOT NULL REFERENCES faculty(id) ON DELETE RESTRICT,
    semester_id    UUID         NOT NULL REFERENCES semesters(id) ON DELETE RESTRICT,
    file_name      VARCHAR(255) NOT NULL,
    file_path      VARCHAR(500) NOT NULL,
    total_rows     INT,
    processed_rows INT          NOT NULL DEFAULT 0,
    success_rows   INT          NOT NULL DEFAULT 0,
    error_rows     INT          NOT NULL DEFAULT 0,
    status         task_status  NOT NULL DEFAULT 'pending',
    error_detail   JSONB,
    -- Array of { row_number, reason } objects for failed rows
    started_at     TIMESTAMPTZ,
    completed_at   TIMESTAMPTZ,
    created_at     TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_import_task_id UNIQUE (task_id)
);

CREATE INDEX idx_att_import_status   ON attendance_imports (status);
CREATE INDEX idx_att_import_uploader ON attendance_imports (uploaded_by);

COMMENT ON COLUMN attendance_imports.error_detail
    IS 'JSONB array of {row_number, admission_number, reason} for each failed CSV row';


-- =============================================================================
-- SECTION 6 — TIMETABLE MANAGEMENT
-- Module: slot-based schedule builder, conflict detection, faculty allocation
-- =============================================================================

-- ---------------------------------------------------------------------------
-- 6.1  classrooms
-- ---------------------------------------------------------------------------
CREATE TABLE classrooms (
    id            UUID      PRIMARY KEY DEFAULT uuid_generate_v4(),
    room_number   VARCHAR(20) NOT NULL,
    building      VARCHAR(80) NOT NULL,
    floor_number  SMALLINT,
    capacity      SMALLINT    NOT NULL,
    room_type     room_type   NOT NULL DEFAULT 'lecture_hall',
    has_projector BOOLEAN     NOT NULL DEFAULT FALSE,
    has_ac        BOOLEAN     NOT NULL DEFAULT FALSE,
    is_active     BOOLEAN     NOT NULL DEFAULT TRUE,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_room_number UNIQUE (room_number),
    CONSTRAINT chk_capacity   CHECK  (capacity BETWEEN 1 AND 2000)
);

COMMENT ON TABLE classrooms IS 'Physical teaching spaces available for scheduling';


-- ---------------------------------------------------------------------------
-- 6.2  timetable
-- ---------------------------------------------------------------------------
CREATE TABLE timetable (
    id          UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
    semester_id UUID        NOT NULL REFERENCES semesters(id)  ON DELETE CASCADE,
    batch_id    UUID        NOT NULL REFERENCES batches(id)    ON DELETE CASCADE,
    subject_id  UUID        NOT NULL REFERENCES subjects(id)   ON DELETE RESTRICT,
    faculty_id  UUID        NOT NULL REFERENCES faculty(id)    ON DELETE RESTRICT,
    classroom_id UUID       NOT NULL REFERENCES classrooms(id) ON DELETE RESTRICT,
    day_of_week day_of_week NOT NULL,
    slot_start  TIME        NOT NULL,
    slot_end    TIME        NOT NULL,
    is_active   BOOLEAN     NOT NULL DEFAULT TRUE,
    created_by  VARCHAR(80),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT chk_slot_end_after_start  CHECK (slot_end > slot_start),
    CONSTRAINT chk_slot_min_30_min       CHECK (
        slot_end - slot_start >= INTERVAL '30 minutes'
    )
);

-- ── Three conflict-detection partial unique indexes (active slots only) ───────

-- Faculty cannot be double-booked in the same slot
CREATE UNIQUE INDEX uq_tt_faculty_slot
    ON timetable (faculty_id, day_of_week, slot_start, slot_end)
    WHERE is_active = TRUE;

-- Room cannot be double-booked in the same slot
CREATE UNIQUE INDEX uq_tt_room_slot
    ON timetable (classroom_id, day_of_week, slot_start, slot_end)
    WHERE is_active = TRUE;

-- Batch cannot have two classes simultaneously
CREATE UNIQUE INDEX uq_tt_batch_slot
    ON timetable (batch_id, day_of_week, slot_start, slot_end)
    WHERE is_active = TRUE;

-- Supporting retrieval indexes
CREATE INDEX idx_tt_semester    ON timetable (semester_id)  WHERE is_active = TRUE;
CREATE INDEX idx_tt_batch       ON timetable (batch_id)     WHERE is_active = TRUE;
CREATE INDEX idx_tt_faculty     ON timetable (faculty_id)   WHERE is_active = TRUE;
CREATE INDEX idx_tt_classroom   ON timetable (classroom_id) WHERE is_active = TRUE;
CREATE INDEX idx_tt_day         ON timetable (day_of_week)  WHERE is_active = TRUE;

COMMENT ON TABLE timetable
    IS 'Slot-based schedule. Three partial unique indexes enforce '
       'faculty/room/batch conflict detection on active rows.';


-- =============================================================================
-- SECTION 7 — RESULT PROCESSING
-- Module: marks entry, SGPA/CGPA calculation, marksheet PDF generation
-- =============================================================================

CREATE TABLE marks (
    id             UUID         PRIMARY KEY DEFAULT uuid_generate_v4(),
    student_id     UUID         NOT NULL REFERENCES students(id)  ON DELETE RESTRICT,
    subject_id     UUID         NOT NULL REFERENCES subjects(id)  ON DELETE RESTRICT,
    semester_id    UUID         NOT NULL REFERENCES semesters(id) ON DELETE RESTRICT,
    batch_id       UUID         NOT NULL REFERENCES batches(id)   ON DELETE RESTRICT,

    -- Raw marks (NULL until entered; stays NULL if student was absent)
    internal_marks NUMERIC(5,2),
    external_marks NUMERIC(5,2),
    total_marks    NUMERIC(5,2) GENERATED ALWAYS AS (
                       COALESCE(internal_marks, 0) + COALESCE(external_marks, 0)
                   ) STORED,

    -- Grading (populated by the result service after marks entry is finalised)
    grade_point    NUMERIC(3,1),
    -- 10-point scale: O=10, A+=9, A=8, B+=7, B=6, C=5, P=4, F=0
    grade_letter   grade_letter,
    is_pass        BOOLEAN,
    is_absent      BOOLEAN      NOT NULL DEFAULT FALSE,
    -- TRUE when student did not appear for the exam (Ab grade)

    -- Semester performance (computed and cached after full semester processing)
    sgpa           NUMERIC(4,2),
    -- Computed: Σ(grade_point × credits) / Σ(credits) for this semester
    cgpa           NUMERIC(4,2),
    -- Computed: cumulative up to and including this semester

    -- Result lifecycle flags
    is_declared    BOOLEAN      NOT NULL DEFAULT FALSE,
    -- FALSE = draft/entry mode; TRUE = officially published
    declared_at    TIMESTAMPTZ,
    declared_by    VARCHAR(80),

    -- Marksheet PDF (generated by Celery after declaration)
    marksheet_path VARCHAR(500),

    -- Audit
    entered_by     VARCHAR(80),
    created_at     TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at     TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    -- One marks row per student per subject per semester
    CONSTRAINT uq_marks_entry UNIQUE (student_id, subject_id, semester_id),

    CONSTRAINT chk_internal_marks  CHECK (internal_marks  IS NULL OR internal_marks  >= 0),
    CONSTRAINT chk_external_marks  CHECK (external_marks  IS NULL OR external_marks  >= 0),
    CONSTRAINT chk_grade_point_rng CHECK (grade_point     IS NULL OR (grade_point >= 0 AND grade_point <= 10)),
    CONSTRAINT chk_sgpa_range      CHECK (sgpa            IS NULL OR (sgpa  >= 0 AND sgpa  <= 10)),
    CONSTRAINT chk_cgpa_range      CHECK (cgpa            IS NULL OR (cgpa  >= 0 AND cgpa  <= 10)),
    CONSTRAINT chk_absent_no_marks CHECK (
        -- If absent, internal and external must both be NULL or 0
        is_absent = FALSE
        OR (COALESCE(internal_marks, 0) = 0 AND COALESCE(external_marks, 0) = 0)
    )
);

CREATE INDEX idx_marks_student   ON marks (student_id);
CREATE INDEX idx_marks_semester  ON marks (semester_id);
CREATE INDEX idx_marks_subject   ON marks (subject_id);
CREATE INDEX idx_marks_batch     ON marks (batch_id);
CREATE INDEX idx_marks_declared  ON marks (semester_id, is_declared);

COMMENT ON COLUMN marks.total_marks
    IS 'Generated: COALESCE(internal, 0) + COALESCE(external, 0)';
COMMENT ON COLUMN marks.sgpa
    IS 'Σ(grade_point × credits) / Σ(credits) for all subjects in this semester';
COMMENT ON COLUMN marks.cgpa
    IS 'Cumulative GPA across all semesters completed up to this one; '
       'recomputed and cached here after each semester result is declared';
COMMENT ON COLUMN marks.marksheet_path
    IS 'Celery-generated PDF path; NULL until result is declared';


-- =============================================================================
-- SECTION 8 — ALUMNI & PASSOUT WORKFLOW
-- Module: passout processing, degree/migration certificate generation,
--         alumni directory
-- =============================================================================

-- ---------------------------------------------------------------------------
-- 8.1  passout_records
-- ---------------------------------------------------------------------------
CREATE TABLE passout_records (
    id                    UUID         PRIMARY KEY DEFAULT uuid_generate_v4(),
    student_id            UUID         NOT NULL REFERENCES students(id) ON DELETE RESTRICT,
    batch_id              UUID         NOT NULL REFERENCES batches(id)  ON DELETE RESTRICT,
    graduation_year       SMALLINT     NOT NULL,
    passout_year          SMALLINT     NOT NULL,
    final_cgpa            NUMERIC(4,2),
    total_backlogs        SMALLINT     NOT NULL DEFAULT 0,
    degree_cert_number    VARCHAR(50),
    degree_cert_path      VARCHAR(500),   -- Celery-generated PDF
    migration_cert_number VARCHAR(50),
    migration_cert_path   VARCHAR(500),   -- Celery-generated PDF
    cert_generated_at     TIMESTAMPTZ,
    processed_by          VARCHAR(80)  NOT NULL,
    processed_at          TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    remarks               TEXT,

    -- One passout record per student
    CONSTRAINT uq_passout_student UNIQUE (student_id),
    CONSTRAINT chk_final_cgpa     CHECK  (
        final_cgpa IS NULL OR (final_cgpa >= 0 AND final_cgpa <= 10)
    ),
    CONSTRAINT chk_passout_year   CHECK  (passout_year >= graduation_year)
);

CREATE INDEX idx_passout_batch     ON passout_records (batch_id);
CREATE INDEX idx_passout_grad_year ON passout_records (graduation_year);

COMMENT ON TABLE passout_records
    IS 'Created during the passout workflow; triggers alumni record creation '
       'and changes students.status to passout';


-- ---------------------------------------------------------------------------
-- 8.2  alumni
-- ---------------------------------------------------------------------------
CREATE TABLE alumni (
    id                    UUID         PRIMARY KEY DEFAULT uuid_generate_v4(),
    student_id            UUID         NOT NULL REFERENCES students(id)         ON DELETE RESTRICT,
    passout_record_id     UUID         NOT NULL REFERENCES passout_records(id)  ON DELETE RESTRICT,

    -- Employment
    employment_status     VARCHAR(30)  DEFAULT 'unknown',
    -- employed | higher_studies | self_employed | unemployed | unknown
    company_name          VARCHAR(200),
    designation           VARCHAR(150),
    package_lpa           NUMERIC(6,2),
    company_city          VARCHAR(80),
    company_country       VARCHAR(60)  DEFAULT 'India',
    joined_date           DATE,

    -- Higher education
    higher_studies_inst   VARCHAR(200),
    higher_studies_prog   VARCHAR(150),
    higher_studies_country VARCHAR(60),
    higher_studies_year   SMALLINT,

    -- Current contact (may differ from student record)
    current_mobile        VARCHAR(15),
    current_email         VARCHAR(150),
    current_city          VARCHAR(80),
    current_state         VARCHAR(60),
    linkedin_url          VARCHAR(300),

    is_contactable        BOOLEAN      NOT NULL DEFAULT TRUE,
    opted_newsletter      BOOLEAN      NOT NULL DEFAULT TRUE,
    profile_updated_at    TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    created_at            TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at            TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_alumni_student        UNIQUE (student_id),
    CONSTRAINT uq_alumni_passout_record UNIQUE (passout_record_id),
    CONSTRAINT chk_package_positive     CHECK  (package_lpa IS NULL OR package_lpa > 0)
);

CREATE INDEX idx_alumni_company   ON alumni (company_name) WHERE company_name IS NOT NULL;
CREATE INDEX idx_alumni_city      ON alumni (current_city);
CREATE INDEX idx_alumni_status    ON alumni (employment_status);

COMMENT ON TABLE alumni
    IS 'Extended profile for graduated students; 1:1 with students and passout_records';


-- =============================================================================
-- SECTION 9 — BACKGROUND TASK TRACKING  (PDF generation, CSV imports)
-- =============================================================================

CREATE TABLE background_tasks (
    id            UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
    task_id       VARCHAR(100) NOT NULL,
    task_name     VARCHAR(100) NOT NULL,
    triggered_by  VARCHAR(80),
    status        task_status  NOT NULL DEFAULT 'pending',
    progress_pct  SMALLINT     NOT NULL DEFAULT 0,
    result_url    VARCHAR(500),
    error_message TEXT,
    payload       JSONB,
    started_at    TIMESTAMPTZ,
    completed_at  TIMESTAMPTZ,
    created_at    TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_bg_task_id  UNIQUE (task_id),
    CONSTRAINT chk_progress   CHECK  (progress_pct BETWEEN 0 AND 100)
);

CREATE INDEX idx_bg_tasks_status  ON background_tasks (status);
CREATE INDEX idx_bg_tasks_name    ON background_tasks (task_name);
CREATE INDEX idx_bg_tasks_created ON background_tasks (created_at DESC);

COMMENT ON TABLE background_tasks
    IS 'Tracks every Celery job (PDF receipt, marksheet, certificate, CSV import). '
       'Frontend polls GET /api/v1/tasks/{task_id} until status = success.';


-- =============================================================================
-- SECTION 10 — UPDATED_AT TRIGGER
-- =============================================================================

CREATE OR REPLACE FUNCTION set_updated_at()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$;

DO $$
DECLARE t TEXT;
BEGIN
    FOREACH t IN ARRAY ARRAY[
        'departments', 'courses', 'batches', 'semesters',
        'faculty', 'subjects',
        'students', 'fee_categories', 'fee_structures',
        'fee_ledger', 'classrooms', 'timetable',
        'marks', 'alumni'
    ] LOOP
        EXECUTE format(
            'CREATE TRIGGER trg_%s_updated_at
             BEFORE UPDATE ON %I
             FOR EACH ROW EXECUTE FUNCTION set_updated_at()',
            t, t
        );
    END LOOP;
END;
$$;


-- =============================================================================
-- SECTION 11 — VIEWS
-- =============================================================================

-- Student summary (used by dashboard and search endpoints)
CREATE VIEW v_student_summary AS
SELECT
    s.id, s.admission_number, s.roll_number, s.full_name,
    s.mobile, s.email, s.gender, s.category, s.status, s.admission_year,
    d.dept_name, d.dept_code,
    c.course_name, c.course_code,
    b.batch_name,
    sem.semester_number AS current_semester
FROM students s
JOIN departments d ON d.id = s.dept_id
JOIN courses c     ON c.id = s.course_id
JOIN batches b     ON b.id = s.batch_id
LEFT JOIN semesters sem ON sem.id = s.current_sem_id
WHERE s.is_deleted = FALSE;


-- Fee dues summary per student
CREATE VIEW v_fee_dues_summary AS
SELECT
    fl.student_id,
    s.admission_number, s.full_name,
    d.dept_name, b.batch_name,
    SUM(fl.amount_due)  AS total_due,
    SUM(fl.amount_paid) AS total_paid,
    SUM(fl.fine_amount) AS total_fine,
    SUM(fl.balance)     AS total_balance,
    COUNT(*) FILTER (WHERE fl.status IN ('unpaid','partial','overdue')) AS pending_items
FROM fee_ledger fl
JOIN students s     ON s.id = fl.student_id
JOIN departments d  ON d.id = s.dept_id
JOIN batches b      ON b.id = s.batch_id
WHERE s.is_deleted = FALSE
GROUP BY fl.student_id, s.admission_number, s.full_name, d.dept_name, b.batch_name;


-- Attendance percentage per student per subject (used by absentee / defaulter reports)
CREATE VIEW v_attendance_summary AS
SELECT
    ar.student_id,
    ar.semester_id,
    ar.subject_id,
    sub.subject_code,
    sub.subject_name,
    COUNT(*)                                                         AS total_classes,
    COUNT(*) FILTER (WHERE ar.status = 'present')                   AS present_count,
    COUNT(*) FILTER (WHERE ar.status = 'absent')                    AS absent_count,
    COUNT(*) FILTER (WHERE ar.status IN ('leave','medical_leave'))   AS leave_count,
    ROUND(
        COUNT(*) FILTER (WHERE ar.status = 'present') * 100.0
        / NULLIF(COUNT(*), 0),
        2
    ) AS attendance_pct
FROM attendance_records ar
JOIN subjects sub ON sub.id = ar.subject_id
GROUP BY ar.student_id, ar.semester_id, ar.subject_id,
         sub.subject_code, sub.subject_name;


-- Faculty workload view (for workload tracking in Faculty module)
CREATE VIEW v_faculty_workload AS
SELECT
    f.id           AS faculty_id,
    f.faculty_code,
    f.full_name,
    d.dept_name,
    f.max_weekly_hours,
    COUNT(t.id)    AS total_assigned_slots,
    ROUND(
        COALESCE(SUM(
            EXTRACT(EPOCH FROM (t.slot_end - t.slot_start)) / 3600.0
        ), 0)::NUMERIC, 2
    )              AS total_hours_per_week,
    f.max_weekly_hours - ROUND(
        COALESCE(SUM(
            EXTRACT(EPOCH FROM (t.slot_end - t.slot_start)) / 3600.0
        ), 0)::NUMERIC, 2
    )              AS remaining_hours
FROM faculty f
JOIN departments d ON d.id = f.dept_id
LEFT JOIN timetable t ON t.faculty_id = f.id AND t.is_active = TRUE
WHERE f.is_active = TRUE
GROUP BY f.id, f.faculty_code, f.full_name, d.dept_name, f.max_weekly_hours;


-- Result summary per student per semester
CREATE VIEW v_result_summary AS
SELECT
    m.student_id,
    m.semester_id,
    m.batch_id,
    s.full_name,
    s.roll_number,
    sem.semester_number,
    COUNT(m.id)                                    AS total_subjects,
    COUNT(m.id) FILTER (WHERE m.is_pass = TRUE)    AS subjects_passed,
    COUNT(m.id) FILTER (WHERE m.is_pass = FALSE
                          AND m.is_absent = FALSE) AS subjects_failed,
    COUNT(m.id) FILTER (WHERE m.is_absent = TRUE)  AS subjects_absent,
    -- Take SGPA/CGPA from any declared row for this semester (they are identical)
    MAX(m.sgpa) FILTER (WHERE m.is_declared = TRUE) AS sgpa,
    MAX(m.cgpa) FILTER (WHERE m.is_declared = TRUE) AS cgpa,
    BOOL_AND(m.is_declared)                         AS fully_declared
FROM marks m
JOIN students s   ON s.id = m.student_id
JOIN semesters sem ON sem.id = m.semester_id
GROUP BY m.student_id, m.semester_id, m.batch_id,
         s.full_name, s.roll_number, sem.semester_number;


-- v_co_po_matrix removed — college is already NBA accredited


-- =============================================================================
-- SECTION 12 — SEED DATA
-- =============================================================================

-- Departments (CSE, ECE, MECH, CIVIL — actual four departments)
INSERT INTO departments (id, dept_code, dept_name, hod_name, hod_email, established_year) VALUES
    ('a1000000-0000-0000-0000-000000000001','CSE',  'Computer Science & Engineering',      'Dr. Rajesh Sharma',  'hod.cse@college.edu',   2001),
    ('a1000000-0000-0000-0000-000000000002','ECE',  'Electronics & Communication Engg.',   'Dr. Priya Nair',     'hod.ece@college.edu',   2001),
    ('a1000000-0000-0000-0000-000000000003','MECH', 'Mechanical Engineering',              'Dr. Amit Verma',     'hod.mech@college.edu',  2001),
    ('a1000000-0000-0000-0000-000000000004','CIVIL','Civil Engineering',                   'Dr. Sunita Singh',   'hod.civil@college.edu', 2002);

-- Courses (one B.Tech per department)
INSERT INTO courses (id, dept_id, course_code, course_name, degree_type, duration_years, total_semesters) VALUES
    ('b1000000-0000-0000-0000-000000000001','a1000000-0000-0000-0000-000000000001','BTECH-CSE',  'B.Tech Computer Science & Engg.',    'b.tech',4,8),
    ('b1000000-0000-0000-0000-000000000002','a1000000-0000-0000-0000-000000000002','BTECH-ECE',  'B.Tech Electronics & Comm. Engg.',   'b.tech',4,8),
    ('b1000000-0000-0000-0000-000000000003','a1000000-0000-0000-0000-000000000003','BTECH-MECH', 'B.Tech Mechanical Engineering',      'b.tech',4,8),
    ('b1000000-0000-0000-0000-000000000004','a1000000-0000-0000-0000-000000000004','BTECH-CIVIL','B.Tech Civil Engineering',           'b.tech',4,8);

-- Batches (one per department, 2021 admission year)
INSERT INTO batches (id, course_id, dept_id, batch_name, admission_year, passout_year, max_intake) VALUES
    ('c1000000-0000-0000-0000-000000000001','b1000000-0000-0000-0000-000000000001','a1000000-0000-0000-0000-000000000001','CSE-2021-25',  2021,2025,60),
    ('c1000000-0000-0000-0000-000000000002','b1000000-0000-0000-0000-000000000001','a1000000-0000-0000-0000-000000000001','CSE-2022-26',  2022,2026,60),
    ('c1000000-0000-0000-0000-000000000003','b1000000-0000-0000-0000-000000000002','a1000000-0000-0000-0000-000000000002','ECE-2021-25',  2021,2025,60),
    ('c1000000-0000-0000-0000-000000000004','b1000000-0000-0000-0000-000000000004','a1000000-0000-0000-0000-000000000004','CIVIL-2021-25',2021,2025,60);

-- Semesters (CS-2021-25 — all 8; current = Sem 7)
INSERT INTO semesters (id, batch_id, semester_number, academic_year, start_date, end_date, is_current, is_locked) VALUES
    ('d1000000-0000-0000-0000-000000000001','c1000000-0000-0000-0000-000000000001',1,2021,'2021-08-01','2021-12-31',FALSE,TRUE),
    ('d1000000-0000-0000-0000-000000000002','c1000000-0000-0000-0000-000000000001',2,2022,'2022-01-10','2022-05-31',FALSE,TRUE),
    ('d1000000-0000-0000-0000-000000000003','c1000000-0000-0000-0000-000000000001',3,2022,'2022-08-01','2022-12-31',FALSE,TRUE),
    ('d1000000-0000-0000-0000-000000000004','c1000000-0000-0000-0000-000000000001',4,2023,'2023-01-10','2023-05-31',FALSE,TRUE),
    ('d1000000-0000-0000-0000-000000000005','c1000000-0000-0000-0000-000000000001',5,2023,'2023-08-01','2023-12-31',FALSE,TRUE),
    ('d1000000-0000-0000-0000-000000000006','c1000000-0000-0000-0000-000000000001',6,2024,'2024-01-10','2024-05-31',FALSE,TRUE),
    ('d1000000-0000-0000-0000-000000000007','c1000000-0000-0000-0000-000000000001',7,2024,'2024-08-01','2024-12-31',TRUE, FALSE),
    ('d1000000-0000-0000-0000-000000000008','c1000000-0000-0000-0000-000000000001',8,2025,'2025-01-10','2025-05-31',FALSE,FALSE),
    -- CS-2022-26 (Sem 5 current)
    ('d1000000-0000-0000-0000-000000000011','c1000000-0000-0000-0000-000000000002',1,2022,'2022-08-01','2022-12-31',FALSE,TRUE),
    ('d1000000-0000-0000-0000-000000000012','c1000000-0000-0000-0000-000000000002',2,2023,'2023-01-10','2023-05-31',FALSE,TRUE),
    ('d1000000-0000-0000-0000-000000000013','c1000000-0000-0000-0000-000000000002',3,2023,'2023-08-01','2023-12-31',FALSE,TRUE),
    ('d1000000-0000-0000-0000-000000000014','c1000000-0000-0000-0000-000000000002',4,2024,'2024-01-10','2024-05-31',FALSE,FALSE),
    ('d1000000-0000-0000-0000-000000000015','c1000000-0000-0000-0000-000000000002',5,2024,'2024-08-01','2024-12-31',TRUE, FALSE);

-- Sequences
-- Roll number format: CO{YY}{SEQ:03d} — one sequence per admission year, resets each year.
-- e.g. key 'roll-CO-24' generates CO24001, CO24002 ... CO24339, CO24340 ...
-- Admission number format: ADM-{YEAR}-{DEPT}-{SEQ:03d} — one sequence per dept per year.
INSERT INTO sequences (sequence_key, last_value) VALUES
    -- Roll number counters (single college-wide sequence per year)
    ('roll-CO-21', 339),   -- 2021 batch: last issued was CO21339
    ('roll-CO-22', 0),     -- 2022 batch: not yet started
    ('roll-CO-23', 0),     -- 2023 batch: not yet started
    ('roll-CO-24', 0),     -- 2024 batch: not yet started
    -- Admission number counters (per department per year)
    ('admission-CSE-2021',  60),
    ('admission-ECE-2021',  60),
    ('admission-MECH-2021', 60),
    ('admission-CIVIL-2021',60),
    ('admission-CSE-2024',  0),
    -- Fee receipt counter
    ('receipt-2024', 100);

-- Faculty (sample across all four departments)
INSERT INTO faculty (id, dept_id, faculty_code, full_name, designation, specialisation, email, mobile, max_weekly_hours) VALUES
    ('f1000000-0000-0000-0000-000000000001','a1000000-0000-0000-0000-000000000001','FAC-CSE-01','Dr. Neha Joshi',    'associate_professor','Machine Learning & AI',       'neha.joshi@college.edu',   '9876600001',18),
    ('f1000000-0000-0000-0000-000000000002','a1000000-0000-0000-0000-000000000001','FAC-CSE-02','Prof. Rahul Bose',  'assistant_professor','Cloud Computing & Networks',  'rahul.bose@college.edu',   '9876600002',18),
    ('f1000000-0000-0000-0000-000000000003','a1000000-0000-0000-0000-000000000001','FAC-CSE-03','Dr. Amit Kumar',    'professor',          'Databases & Data Science',    'amit.kumar@college.edu',   '9876600003',16),
    ('f1000000-0000-0000-0000-000000000004','a1000000-0000-0000-0000-000000000002','FAC-ECE-01','Dr. Sunita Rao',    'professor',          'VLSI & Embedded Systems',     'sunita.rao@college.edu',   '9876600004',16),
    ('f1000000-0000-0000-0000-000000000005','a1000000-0000-0000-0000-000000000003','FAC-MECH-01','Dr. Ravi Tiwari',  'associate_professor','Thermal Engineering',         'ravi.tiwari@college.edu',  '9876600005',18),
    ('f1000000-0000-0000-0000-000000000006','a1000000-0000-0000-0000-000000000004','FAC-CIVIL-01','Dr. Meena Iyer',  'associate_professor','Structural Engineering',      'meena.iyer@college.edu',   '9876600006',18);

-- Fee categories
INSERT INTO fee_categories (id, name, code, description, is_mandatory, display_order) VALUES
    ('e1000000-0000-0000-0000-000000000001','Tuition Fee',       'TUITION',  'Semester tuition charges',         TRUE, 1),
    ('e1000000-0000-0000-0000-000000000002','Examination Fee',   'EXAM',     'Semester examination charges',     TRUE, 2),
    ('e1000000-0000-0000-0000-000000000003','Library Fee',       'LIBRARY',  'Annual library membership',        TRUE, 3),
    ('e1000000-0000-0000-0000-000000000004','Hostel Fee',        'HOSTEL',   'Semester hostel accommodation',    FALSE,4),
    ('e1000000-0000-0000-0000-000000000005','Transport Fee',     'TRANSPORT','Semester bus/transport charges',   FALSE,5),
    ('e1000000-0000-0000-0000-000000000006','Miscellaneous Fee', 'MISC',     'Sports, cultural, tech fest etc.', TRUE, 6),
    ('e1000000-0000-0000-0000-000000000007','Development Fee',   'DEV',      'Infrastructure & lab development', TRUE, 7);

-- Subjects (CS B.Tech Sem 7 sample)
INSERT INTO subjects (id, course_id, subject_code, subject_name, semester_number, credits, subject_type, max_internal, max_external, pass_marks) VALUES
    ('51000000-0000-0000-0000-000000000001','b1000000-0000-0000-0000-000000000001','CS701','Machine Learning',         7,3,'theory',30,70,40),
    ('51000000-0000-0000-0000-000000000002','b1000000-0000-0000-0000-000000000001','CS702','Cloud Computing',          7,3,'theory',30,70,40),
    ('51000000-0000-0000-0000-000000000003','b1000000-0000-0000-0000-000000000001','CS703','ML Lab',                   7,2,'lab',   50,50,40),
    ('51000000-0000-0000-0000-000000000004','b1000000-0000-0000-0000-000000000001','CS704','Project Seminar',          7,2,'seminar',100,0,50),
    ('51000000-0000-0000-0000-000000000005','b1000000-0000-0000-0000-000000000001','CS705','Software Engineering',     7,3,'theory',30,70,40),
    ('51000000-0000-0000-0000-000000000006','b1000000-0000-0000-0000-000000000001','CS601','Database Management',      6,3,'theory',30,70,40),
    ('51000000-0000-0000-0000-000000000007','b1000000-0000-0000-0000-000000000001','CS602','Computer Networks',        6,3,'theory',30,70,40);

-- Classrooms
INSERT INTO classrooms (id, room_number, building, floor_number, capacity, room_type, has_projector) VALUES
    ('41000000-0000-0000-0000-000000000001','A101',    'Block A',  1, 60, 'lecture_hall',TRUE),
    ('41000000-0000-0000-0000-000000000002','A102',    'Block A',  1, 60, 'lecture_hall',TRUE),
    ('41000000-0000-0000-0000-000000000003','A201',    'Block A',  2, 60, 'lecture_hall',TRUE),
    ('41000000-0000-0000-0000-000000000004','CS-LAB-1','CS Block', 1, 40, 'lab',         TRUE),
    ('41000000-0000-0000-0000-000000000005','SEMHALL', 'Main',     1,150, 'seminar_hall',TRUE);

-- Students (3 CSE-2021 batch samples — roll numbers use CO format)
INSERT INTO students (id, admission_number, roll_number, reg_number,
    full_name, father_name, mother_name, dob, gender, category, blood_group,
    mobile, email, address, state, district, pincode,
    dept_id, course_id, batch_id, current_sem_id, admission_year, status, created_by)
VALUES
    ('81000000-0000-0000-0000-000000000001',
     'ADM-2021-CSE-001','CO21001','UNIV/CSE/2021/001',
     'Arjun Mehta','Rajesh Mehta','Sunita Mehta',
     '2003-04-12','male','general','B+',
     '9876500001','arjun.mehta@student.edu',
     '12 Rose Garden Sector 22','Punjab','Ludhiana','141001',
     'a1000000-0000-0000-0000-000000000001',
     'b1000000-0000-0000-0000-000000000001',
     'c1000000-0000-0000-0000-000000000001',
     'd1000000-0000-0000-0000-000000000007',
     2021,'active','admin'),
    ('81000000-0000-0000-0000-000000000002',
     'ADM-2021-CSE-002','CO21002','UNIV/CSE/2021/002',
     'Priya Sharma','Suresh Sharma','Kavita Sharma',
     '2003-07-22','female','obc','O+',
     '9876500002','priya.sharma@student.edu',
     '45 Model Town Phase 2','Punjab','Ludhiana','141002',
     'a1000000-0000-0000-0000-000000000001',
     'b1000000-0000-0000-0000-000000000001',
     'c1000000-0000-0000-0000-000000000001',
     'd1000000-0000-0000-0000-000000000007',
     2021,'active','admin'),
    ('81000000-0000-0000-0000-000000000003',
     'ADM-2021-CSE-003','CO21003','UNIV/CSE/2021/003',
     'Rohan Kapoor','Deepak Kapoor','Meena Kapoor',
     '2003-01-08','male','sc','A+',
     '9876500003','rohan.kapoor@student.edu',
     '78 Civil Lines','Punjab','Amritsar','143001',
     'a1000000-0000-0000-0000-000000000001',
     'b1000000-0000-0000-0000-000000000001',
     'c1000000-0000-0000-0000-000000000001',
     'd1000000-0000-0000-0000-000000000007',
     2021,'active','admin');

-- Faculty subject assignments (Sem 7, CS-2021-25 batch)
INSERT INTO faculty_subject_assignments (faculty_id, subject_id, semester_id, batch_id) VALUES
    ('f1000000-0000-0000-0000-000000000001','51000000-0000-0000-0000-000000000001','d1000000-0000-0000-0000-000000000007','c1000000-0000-0000-0000-000000000001'),
    ('f1000000-0000-0000-0000-000000000002','51000000-0000-0000-0000-000000000002','d1000000-0000-0000-0000-000000000007','c1000000-0000-0000-0000-000000000001'),
    ('f1000000-0000-0000-0000-000000000001','51000000-0000-0000-0000-000000000003','d1000000-0000-0000-0000-000000000007','c1000000-0000-0000-0000-000000000001'),
    ('f1000000-0000-0000-0000-000000000003','51000000-0000-0000-0000-000000000005','d1000000-0000-0000-0000-000000000007','c1000000-0000-0000-0000-000000000001');

-- Timetable (CS-2021-25 Sem 7, Mon/Tue/Wed)
INSERT INTO timetable (id, semester_id, batch_id, subject_id, faculty_id, classroom_id, day_of_week, slot_start, slot_end) VALUES
    ('71000000-0000-0000-0000-000000000001',
     'd1000000-0000-0000-0000-000000000007','c1000000-0000-0000-0000-000000000001',
     '51000000-0000-0000-0000-000000000001','f1000000-0000-0000-0000-000000000001',
     '41000000-0000-0000-0000-000000000001','monday','09:00','10:00'),
    ('71000000-0000-0000-0000-000000000002',
     'd1000000-0000-0000-0000-000000000007','c1000000-0000-0000-0000-000000000001',
     '51000000-0000-0000-0000-000000000003','f1000000-0000-0000-0000-000000000001',
     '41000000-0000-0000-0000-000000000004','monday','10:00','12:00'),
    ('71000000-0000-0000-0000-000000000003',
     'd1000000-0000-0000-0000-000000000007','c1000000-0000-0000-0000-000000000001',
     '51000000-0000-0000-0000-000000000002','f1000000-0000-0000-0000-000000000002',
     '41000000-0000-0000-0000-000000000001','tuesday','09:00','10:00'),
    ('71000000-0000-0000-0000-000000000004',
     'd1000000-0000-0000-0000-000000000007','c1000000-0000-0000-0000-000000000001',
     '51000000-0000-0000-0000-000000000001','f1000000-0000-0000-0000-000000000001',
     '41000000-0000-0000-0000-000000000002','wednesday','11:00','12:00');

-- Attendance records (sample — CS701 Machine Learning, Sem 7)
INSERT INTO attendance_records (student_id, semester_id, subject_id, marked_by, attendance_date, status) VALUES
    ('81000000-0000-0000-0000-000000000001','d1000000-0000-0000-0000-000000000007','51000000-0000-0000-0000-000000000001','f1000000-0000-0000-0000-000000000001','2024-08-05','present'),
    ('81000000-0000-0000-0000-000000000001','d1000000-0000-0000-0000-000000000007','51000000-0000-0000-0000-000000000001','f1000000-0000-0000-0000-000000000001','2024-08-06','present'),
    ('81000000-0000-0000-0000-000000000001','d1000000-0000-0000-0000-000000000007','51000000-0000-0000-0000-000000000001','f1000000-0000-0000-0000-000000000001','2024-08-08','present'),
    ('81000000-0000-0000-0000-000000000002','d1000000-0000-0000-0000-000000000007','51000000-0000-0000-0000-000000000001','f1000000-0000-0000-0000-000000000001','2024-08-05','present'),
    ('81000000-0000-0000-0000-000000000002','d1000000-0000-0000-0000-000000000007','51000000-0000-0000-0000-000000000001','f1000000-0000-0000-0000-000000000001','2024-08-06','absent'),
    ('81000000-0000-0000-0000-000000000002','d1000000-0000-0000-0000-000000000007','51000000-0000-0000-0000-000000000001','f1000000-0000-0000-0000-000000000001','2024-08-08','absent'),
    ('81000000-0000-0000-0000-000000000003','d1000000-0000-0000-0000-000000000007','51000000-0000-0000-0000-000000000001','f1000000-0000-0000-0000-000000000001','2024-08-05','absent'),
    ('81000000-0000-0000-0000-000000000003','d1000000-0000-0000-0000-000000000007','51000000-0000-0000-0000-000000000001','f1000000-0000-0000-0000-000000000001','2024-08-06','present'),
    ('81000000-0000-0000-0000-000000000003','d1000000-0000-0000-0000-000000000007','51000000-0000-0000-0000-000000000001','f1000000-0000-0000-0000-000000000001','2024-08-08','medical_leave');

-- Marks (Sem 6 — already declared, used for CGPA base)
INSERT INTO marks (student_id, subject_id, semester_id, batch_id,
    internal_marks, external_marks, grade_point, grade_letter, is_pass,
    sgpa, cgpa, is_declared, declared_at, declared_by, entered_by) VALUES
    ('81000000-0000-0000-0000-000000000001',
     '51000000-0000-0000-0000-000000000006',
     'd1000000-0000-0000-0000-000000000006',
     'c1000000-0000-0000-0000-000000000001',
     27,62, 9.0,'A+',TRUE, 8.75,8.60,TRUE,'2024-06-10 10:00:00+05:30','admin','admin'),
    ('81000000-0000-0000-0000-000000000001',
     '51000000-0000-0000-0000-000000000007',
     'd1000000-0000-0000-0000-000000000006',
     'c1000000-0000-0000-0000-000000000001',
     25,58, 8.0,'A', TRUE, 8.75,8.60,TRUE,'2024-06-10 10:00:00+05:30','admin','admin'),
    ('81000000-0000-0000-0000-000000000002',
     '51000000-0000-0000-0000-000000000006',
     'd1000000-0000-0000-0000-000000000006',
     'c1000000-0000-0000-0000-000000000001',
     22,54, 7.0,'B+',TRUE, 7.50,7.40,TRUE,'2024-06-10 10:00:00+05:30','admin','admin');

-- =============================================================================
-- END OF SCHEMA
-- =============================================================================
