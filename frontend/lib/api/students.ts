/**
 * lib/api/students.ts
 * ─────────────────────
 * Typed wrapper functions for every Student and Student Document endpoint.
 * Each function returns the unwrapped data (see client.ts interceptor) and
 * throws ApiError on failure.
 */

import { apiClient } from "./client";
import type {
  Student,
  StudentListItem,
  StudentCreatePayload,
  StudentUpdatePayload,
  StudentStatusUpdatePayload,
  StudentDocument,
  DocumentType,
  PaginationMeta,
} from "@/types/student";

export interface StudentListParams {
  search?: string;
  department_id?: string;
  batch_id?: string;
  course_id?: string;
  status?: string;
  gender?: string;
  category?: string;
  admission_year?: number;
  page?: number;
  limit?: number;
  order_by?: string;
  order_dir?: "asc" | "desc";
}

export interface ListResult<T> {
  items: T[];
  pagination: PaginationMeta;
}

/** GET /students — paginated, filterable list */
export async function listStudents(
  params: StudentListParams = {}
): Promise<ListResult<StudentListItem>> {
  const res = await apiClient.get("/students", { params });
  return {
    items: res.data as StudentListItem[],
    pagination: (res as unknown as { pagination: PaginationMeta }).pagination,
  };
}

/** GET /students/{id} */
export async function getStudent(id: string): Promise<Student> {
  const res = await apiClient.get(`/students/${id}`);
  return res.data as Student;
}

/** POST /students */
export async function createStudent(payload: StudentCreatePayload): Promise<Student> {
  const res = await apiClient.post("/students", payload);
  return res.data as Student;
}

/** PUT /students/{id} */
export async function updateStudent(
  id: string,
  payload: StudentUpdatePayload
): Promise<Student> {
  const res = await apiClient.put(`/students/${id}`, payload);
  return res.data as Student;
}

/** DELETE /students/{id} — soft delete */
export async function deleteStudent(id: string): Promise<void> {
  await apiClient.delete(`/students/${id}`);
}

/** PATCH /students/{id}/status */
export async function updateStudentStatus(
  id: string,
  payload: StudentStatusUpdatePayload
): Promise<Student> {
  const res = await apiClient.patch(`/students/${id}/status`, payload);
  return res.data as Student;
}

/** GET /students/{id}/documents */
export async function listStudentDocuments(studentId: string): Promise<StudentDocument[]> {
  const res = await apiClient.get(`/students/${studentId}/documents`);
  return res.data as StudentDocument[];
}

/** POST /students/{id}/documents — multipart upload */
export async function uploadStudentDocument(
  studentId: string,
  file: File,
  docType: DocumentType,
  notes?: string
): Promise<StudentDocument> {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("doc_type", docType);
  if (notes) formData.append("notes", notes);

  const res = await apiClient.post(
    `/students/${studentId}/documents`,
    formData,
    { headers: { "Content-Type": "multipart/form-data" } }
  );
  return res.data as StudentDocument;
}

/** DELETE /students/{id}/documents/{docId} */
export async function deleteStudentDocument(
  studentId: string,
  docId: string
): Promise<void> {
  await apiClient.delete(`/students/${studentId}/documents/${docId}`);
}

/** PATCH /students/{id}/documents/{docId}/verify */
export async function verifyStudentDocument(
  studentId: string,
  docId: string,
  verifiedBy: string
): Promise<StudentDocument> {
  const res = await apiClient.patch(
    `/students/${studentId}/documents/${docId}/verify`,
    { verified_by: verifiedBy }
  );
  return res.data as StudentDocument;
}