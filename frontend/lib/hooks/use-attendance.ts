"use client";

/**
 * lib/hooks/use-attendance.ts
 * ──────────────────────────────
 * TanStack Query hooks for the Attendance module.
 */

import { useMutation } from "@tanstack/react-query";
import { uploadAttendanceCSV } from "@/lib/api/attendance";

export function useUploadAttendanceCSV() {
  return useMutation({
    mutationFn: ({
      file,
      semesterId,
      facultyId,
    }: {
      file: File;
      semesterId: string;
      facultyId: string;
    }) => uploadAttendanceCSV(file, semesterId, facultyId),
  });
}