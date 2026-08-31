/**
 * types/student.ts
 * ─────────────────
 * TypeScript interfaces mirroring app/schemas/student.py exactly.
 * Field names match the API contract (first_name, phone, department_id)
 * not the internal DB column names.
 */

export type Gender = "male" | "female" | "other";

export type Category = "general" | "obc" | "sc" | "st" | "ews" | "other";

export type BloodGroup =
  | "A+" | "A-" | "B+" | "B-" | "AB+" | "AB-" | "O+" | "O-" | "unknown";

export type StudentStatus =
  | "active" | "suspended" | "detained" | "passout" | "alumni" | "cancelled";

export type DocumentType =
  | "aadhaar"
  | "tenth_marksheet"
  | "twelfth_marksheet"
  | "migration_certificate"
  | "character_certificate"
  | "photograph"
  | "other";

/** Full student record returned by GET /students/{id} */
export interface Student {
  id: string;
  admission_number: string;
  roll_number: string;
  reg_number: string | null;

  first_name: string;
  last_name: string;
  full_name: string;
  father_name: string;
  mother_name: string;
  date_of_birth: string; // ISO date
  gender: Gender;
  category: Category;
  blood_group: BloodGroup;

  email: string;
  phone: string;
  alt_mobile: string | null;

  address: string;
  state: string;
  district: string;
  pincode: string;

  department_id: string;
  course_id: string;
  batch_id: string;
  current_sem_id: string | null;
  admission_year: number;

  status: StudentStatus;
  photo_path: string | null;

  created_by: string | null;
  created_at: string;
  updated_at: string;

  age: number;
  is_active: boolean;
}

/** Thin projection returned by GET /students (list endpoint) */
export interface StudentListItem {
  id: string;
  admission_number: string;
  roll_number: string;
  first_name: string;
  last_name: string;
  full_name: string;
  email: string;
  phone: string;
  department_id: string;
  batch_id: string;
  admission_year: number;
  gender: Gender;
  category: Category;
  status: StudentStatus;
  photo_path: string | null;
  created_at: string;
  is_active: boolean;
}

/** Payload for POST /students */
export interface StudentCreatePayload {
  first_name: string;
  last_name: string;
  father_name: string;
  mother_name: string;
  date_of_birth: string;
  gender: Gender;
  category?: Category;
  blood_group?: BloodGroup;

  email: string;
  phone: string;
  alt_mobile?: string | null;

  address: string;
  state: string;
  district: string;
  pincode: string;

  department_id: string;
  course_id: string;
  batch_id: string;
  current_sem_id?: string | null;
  admission_year: number;

  reg_number?: string | null;
  photo_path?: string | null;
}

/** Payload for PUT /students/{id} — every field optional */
export type StudentUpdatePayload = Partial<StudentCreatePayload>;

export interface StudentStatusUpdatePayload {
  status: StudentStatus;
  reason?: string;
}

export interface StudentDocument {
  id: string;
  student_id: string;
  doc_type: DocumentType;
  original_name: string;
  file_size_kb: number | null;
  mime_type: string | null;
  is_verified: boolean;
  verified_by: string | null;
  verified_at: string | null;
  uploaded_at: string;
  notes: string | null;
}

export interface PaginationMeta {
  page: number;
  limit: number;
  total: number;
  pages: number;
}

export interface ApiSuccessResponse<T> {
  success: true;
  message: string;
  data: T;
  pagination?: PaginationMeta;
}

export interface ApiErrorResponse {
  success: false;
  error: string;
  detail?: unknown;
}

export interface Department {
  id: string;
  dept_code: string;
  dept_name: string;
}

export interface Course {
  id: string;
  dept_id: string;
  course_code: string;
  course_name: string;
}

export interface Batch {
  id: string;
  course_id: string;
  dept_id: string;
  batch_name: string;
  admission_year: number;
}

export const DOCUMENT_TYPE_LABELS: Record<DocumentType, string> = {
  aadhaar: "Aadhaar Card",
  tenth_marksheet: "10th Marksheet",
  twelfth_marksheet: "12th Marksheet",
  migration_certificate: "Migration Certificate",
  character_certificate: "Character Certificate",
  photograph: "Photograph",
  other: "Other Document",
};

export const STATUS_LABELS: Record<StudentStatus, string> = {
  active: "Active",
  suspended: "Suspended",
  detained: "Detained",
  passout: "Passed Out",
  alumni: "Alumni",
  cancelled: "Cancelled",
};