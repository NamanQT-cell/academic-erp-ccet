/**
 * lib/api/attendance.ts
 * ────────────────────────
 * Typed wrapper functions for the Attendance module.
 */

import { apiClient } from "./client";
import type { CSVUploadResult } from "@/types/attendance";

/** POST /attendance/upload/csv — multipart upload */
export async function uploadAttendanceCSV(
  file: File,
  semesterId: string,
  facultyId: string
): Promise<CSVUploadResult> {
  const formData = new FormData();
  formData.append("file", file);

  const res = await apiClient.post("/attendance/upload/csv", formData, {
    params: { semester_id: semesterId, faculty_id: facultyId },
    headers: { "Content-Type": "multipart/form-data" },
  });
  return res.data as CSVUploadResult;
}