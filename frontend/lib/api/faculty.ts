/**
 * lib/api/faculty.ts
 * ───────────────────
 * Typed wrappers for every Faculty & Course Management endpoint.
 * Matches the pattern in lib/api/students.ts — uses apiClient, returns
 * unwrapped data, throws ApiError on failure.
 */

import { apiClient } from "./client";
import type {
  Faculty,
  FacultyCreatePayload,
  FacultyUpdatePayload,
  FacultyWorkload,
  Subject,
  SubjectCreatePayload,
  SubjectUpdatePayload,
  Assignment,
  AssignmentCreatePayload,
} from "@/types/faculty";

// ── Faculty ────────────────────────────────────────────────────────────────

/** POST /faculty */
export async function createFaculty(
  payload: FacultyCreatePayload
): Promise<Faculty> {
  const res = await apiClient.post("/faculty", payload);
  return res.data as Faculty;
}

/** GET /faculty */
export async function listFaculty(params?: {
  dept_id?: string;
  active_only?: boolean;
}): Promise<Faculty[]> {
  const res = await apiClient.get("/faculty", { params });
  return res.data as Faculty[];
}

/** GET /faculty/{id} */
export async function getFaculty(id: string): Promise<Faculty> {
  const res = await apiClient.get(`/faculty/${id}`);
  return res.data as Faculty;
}

/** PUT /faculty/{id} */
export async function updateFaculty(
  id: string,
  payload: FacultyUpdatePayload
): Promise<Faculty> {
  const res = await apiClient.put(`/faculty/${id}`, payload);
  return res.data as Faculty;
}

/** DELETE /faculty/{id} — soft deactivate */
export async function deactivateFaculty(id: string): Promise<void> {
  await apiClient.delete(`/faculty/${id}`);
}

// ── Subjects ───────────────────────────────────────────────────────────────

/** POST /faculty/subjects */
export async function createSubject(
  payload: SubjectCreatePayload
): Promise<Subject> {
  const res = await apiClient.post("/faculty/subjects", payload);
  return res.data as Subject;
}

/** GET /faculty/subjects */
export async function listSubjects(params?: {
  course_id?: string;
  semester_number?: number;
  active_only?: boolean;
}): Promise<Subject[]> {
  const res = await apiClient.get("/faculty/subjects", { params });
  return res.data as Subject[];
}

/** GET /faculty/subjects/{id} */
export async function getSubject(id: string): Promise<Subject> {
  const res = await apiClient.get(`/faculty/subjects/${id}`);
  return res.data as Subject;
}

/** PUT /faculty/subjects/{id} */
export async function updateSubject(
  id: string,
  payload: SubjectUpdatePayload
): Promise<Subject> {
  const res = await apiClient.put(`/faculty/subjects/${id}`, payload);
  return res.data as Subject;
}

/** DELETE /faculty/subjects/{id} */
export async function deactivateSubject(id: string): Promise<void> {
  await apiClient.delete(`/faculty/subjects/${id}`);
}

// ── Assignments ────────────────────────────────────────────────────────────

/** POST /faculty/assignments */
export async function createAssignment(
  payload: AssignmentCreatePayload
): Promise<Assignment> {
  const res = await apiClient.post("/faculty/assignments", payload);
  return res.data as Assignment;
}

/** GET /faculty/assignments */
export async function listAssignments(params?: {
  faculty_id?: string;
  subject_id?: string;
  semester_id?: string;
  batch_id?: string;
}): Promise<Assignment[]> {
  const res = await apiClient.get("/faculty/assignments", { params });
  return res.data as Assignment[];
}

/** DELETE /faculty/assignments/{id} */
export async function removeAssignment(id: string): Promise<void> {
  await apiClient.delete(`/faculty/assignments/${id}`);
}

// ── Workload ───────────────────────────────────────────────────────────────

/** GET /faculty/workload — all faculty */
export async function getWorkloadReport(): Promise<FacultyWorkload[]> {
  const res = await apiClient.get("/faculty/workload");
  return res.data as FacultyWorkload[];
}

/** GET /faculty/{id}/workload — one faculty */
export async function getFacultyWorkload(id: string): Promise<FacultyWorkload> {
  const res = await apiClient.get(`/faculty/${id}/workload`);
  return res.data as FacultyWorkload;
}