/**
 * types/faculty.ts
 * ─────────────────
 * TypeScript interfaces mirroring app/models/faculty.py and routers/faculty.py.
 */

export type FacultyDesignation =
  | "professor"
  | "associate_professor"
  | "assistant_professor"
  | "lecturer"
  | "lab_instructor"
  | "hod";

export type SubjectType =
  | "theory"
  | "lab"
  | "project"
  | "seminar"
  | "elective";

// ── Faculty ────────────────────────────────────────────────────────────────

export interface Faculty {
  id: string;
  dept_id: string;
  faculty_code: string;
  full_name: string;
  designation: FacultyDesignation;
  specialisation: string | null;
  email: string;
  mobile: string | null;
  joining_date: string | null;
  max_weekly_hours: number;
  is_active: boolean;
  photo_path: string | null;
  created_at: string;
  updated_at: string;
}

export interface FacultyCreatePayload {
  dept_id: string;
  faculty_code: string;
  full_name: string;
  designation?: FacultyDesignation;
  specialisation?: string | null;
  email: string;
  mobile?: string | null;
  joining_date?: string | null;
  max_weekly_hours?: number;
}

export interface FacultyUpdatePayload {
  full_name?: string;
  designation?: FacultyDesignation;
  specialisation?: string | null;
  email?: string;
  mobile?: string | null;
  joining_date?: string | null;
  max_weekly_hours?: number;
}

// ── Subject ────────────────────────────────────────────────────────────────

export interface Subject {
  id: string;
  course_id: string;
  subject_code: string;
  subject_name: string;
  semester_number: number;
  credits: number;
  subject_type: SubjectType;
  max_internal: number;
  max_external: number;
  pass_marks: number;
  is_active: boolean;
  created_at: string;
}

export interface SubjectCreatePayload {
  course_id: string;
  subject_code: string;
  subject_name: string;
  semester_number: number;
  credits?: number;
  subject_type?: SubjectType;
  max_internal?: number;
  max_external?: number;
  pass_marks?: number;
}

export interface SubjectUpdatePayload {
  subject_name?: string;
  credits?: number;
  subject_type?: SubjectType;
  max_internal?: number;
  max_external?: number;
  pass_marks?: number;
}

// ── Assignment ─────────────────────────────────────────────────────────────

export interface Assignment {
  id: string;
  faculty_id: string;
  faculty_name: string;
  subject_id: string;
  subject_code: string;
  subject_name: string;
  semester_id: string;
  batch_id: string;
  batch_name: string;
  assigned_at: string;
}

export interface AssignmentCreatePayload {
  faculty_id: string;
  subject_id: string;
  semester_id: string;
  batch_id: string;
}

// ── Workload ───────────────────────────────────────────────────────────────

export interface FacultyWorkload {
  faculty_id: string;
  faculty_code: string;
  full_name: string;
  dept_name: string;
  max_weekly_hours: number;
  total_assigned_slots: number;
  total_hours_per_week: number;
  remaining_hours: number;
  is_overloaded: boolean;
}

// ── Display helpers ────────────────────────────────────────────────────────

export const DESIGNATION_LABELS: Record<FacultyDesignation, string> = {
  professor:            "Professor",
  associate_professor:  "Associate Professor",
  assistant_professor:  "Assistant Professor",
  lecturer:             "Lecturer",
  lab_instructor:       "Lab Instructor",
  hod:                  "Head of Department",
};

export const SUBJECT_TYPE_LABELS: Record<SubjectType, string> = {
  theory:   "Theory",
  lab:      "Lab",
  project:  "Project",
  seminar:  "Seminar",
  elective: "Elective",
};

export const SUBJECT_TYPE_COLORS: Record<SubjectType, string> = {
  theory:   "bg-sky-100 text-sky-800 border-sky-200",
  lab:      "bg-emerald-100 text-emerald-800 border-emerald-200",
  project:  "bg-violet-100 text-violet-800 border-violet-200",
  seminar:  "bg-amber-100 text-amber-800 border-amber-200",
  elective: "bg-rose-100 text-rose-800 border-rose-200",
};

// Hardcoded departments matching the college
export const DEPARTMENTS = [
  { code: "CSE",   name: "Computer Science & Engineering (CSE)" },
  { code: "ECE",   name: "Electronics & Communication Engineering (ECE)" },
  { code: "MECH",  name: "Mechanical Engineering (Mech)" },
  { code: "CIVIL", name: "Civil Engineering (Civil)" },
];

export const SEMESTER_OPTIONS = [1, 2, 3, 4, 5, 6, 7, 8];