/**
 * types/attendance.ts
 * ──────────────────────
 * TypeScript interfaces mirroring app/schemas/attendance.py exactly.
 */

export type AttendanceStatus = "present" | "absent" | "leave" | "medical_leave";

export interface CSVRowError {
  row: number;
  admission_number?: string;
  error: string;
}

export interface CSVUploadResult {
  file_name: string;
  total_rows: number;
  success_rows: number;
  error_rows: number;
  errors: CSVRowError[];
}

export const ATTENDANCE_STATUS_LABELS: Record<AttendanceStatus, string> = {
  present: "Present",
  absent: "Absent",
  leave: "Leave",
  medical_leave: "Medical Leave",
};