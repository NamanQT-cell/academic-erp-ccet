"use client";

/**
 * lib/hooks/use-students.ts
 * ────────────────────────────
 * TanStack Query hooks wrapping the student API functions.
 * Centralises cache keys and invalidation so every component that touches
 * student data stays in sync after a mutation.
 */

import {
  useQuery,
  useMutation,
  useQueryClient,
  keepPreviousData,
} from "@tanstack/react-query";
import {
  listStudents,
  getStudent,
  createStudent,
  updateStudent,
  deleteStudent,
  updateStudentStatus,
  listStudentDocuments,
  uploadStudentDocument,
  deleteStudentDocument,
  verifyStudentDocument,
  type StudentListParams,
} from "@/lib/api/students";
import type {
  StudentCreatePayload,
  StudentUpdatePayload,
  StudentStatusUpdatePayload,
  DocumentType,
} from "@/types/student";

const KEYS = {
  list: (params: StudentListParams) => ["students", "list", params] as const,
  detail: (id: string) => ["students", "detail", id] as const,
  documents: (id: string) => ["students", "documents", id] as const,
};

export function useStudentList(params: StudentListParams) {
  return useQuery({
    queryKey: KEYS.list(params),
    queryFn: () => listStudents(params),
    placeholderData: keepPreviousData,
  });
}

export function useStudent(id: string | undefined) {
  return useQuery({
    queryKey: KEYS.detail(id ?? ""),
    queryFn: () => getStudent(id as string),
    enabled: Boolean(id),
  });
}

export function useCreateStudent() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: StudentCreatePayload) => createStudent(payload),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["students", "list"] });
    },
  });
}

export function useUpdateStudent(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: StudentUpdatePayload) => updateStudent(id, payload),
    onSuccess: (updated) => {
      qc.setQueryData(KEYS.detail(id), updated);
      qc.invalidateQueries({ queryKey: ["students", "list"] });
    },
  });
}

export function useDeleteStudent() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => deleteStudent(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["students", "list"] });
    },
  });
}

export function useUpdateStudentStatus(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: StudentStatusUpdatePayload) =>
      updateStudentStatus(id, payload),
    onSuccess: (updated) => {
      qc.setQueryData(KEYS.detail(id), updated);
      qc.invalidateQueries({ queryKey: ["students", "list"] });
    },
  });
}

export function useStudentDocuments(studentId: string | undefined) {
  return useQuery({
    queryKey: KEYS.documents(studentId ?? ""),
    queryFn: () => listStudentDocuments(studentId as string),
    enabled: Boolean(studentId),
  });
}

export function useUploadDocument(studentId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      file,
      docType,
      notes,
    }: {
      file: File;
      docType: DocumentType;
      notes?: string;
    }) => uploadStudentDocument(studentId, file, docType, notes),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: KEYS.documents(studentId) });
    },
  });
}

export function useDeleteDocument(studentId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (docId: string) => deleteStudentDocument(studentId, docId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: KEYS.documents(studentId) });
    },
  });
}

export function useVerifyDocument(studentId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ docId, verifiedBy }: { docId: string; verifiedBy: string }) =>
      verifyStudentDocument(studentId, docId, verifiedBy),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: KEYS.documents(studentId) });
    },
  });
}