/**
 * lib/api/academic.ts
 * ─────────────────────
 * Reference-data lookups for departments, courses, and batches.
 * Used to populate dropdowns in the student admission form.
 *
 * These hit raw SQL-backed read endpoints if you've added them; if your
 * backend doesn't expose /departments, /courses, /batches yet, these calls
 * will 404 until those routers exist. The student admission form falls
 * back to manual UUID entry in that case (see StudentForm.tsx comments).
 */

import { apiClient } from "./client";
import type { Department, Course, Batch } from "@/types/student";

export async function listDepartments(): Promise<Department[]> {
  const res = await apiClient.get("/departments");
  return res.data as Department[];
}

export async function listCourses(deptId?: string): Promise<Course[]> {
  const res = await apiClient.get("/courses", {
    params: deptId ? { dept_id: deptId } : undefined,
  });
  return res.data as Course[];
}

export async function listBatches(courseId?: string): Promise<Batch[]> {
  const res = await apiClient.get("/batches", {
    params: courseId ? { course_id: courseId } : undefined,
  });
  return res.data as Batch[];
}