"use client";

/**
 * lib/hooks/use-faculty.ts
 * ─────────────────────────
 * TanStack Query hooks for the Faculty & Course Management module.
 */

import {
  useQuery,
  useMutation,
  useQueryClient,
} from "@tanstack/react-query";
import {
  listFaculty,
  getFaculty,
  createFaculty,
  updateFaculty,
  deactivateFaculty,
  listSubjects,
  createSubject,
  updateSubject,
  deactivateSubject,
  listAssignments,
  createAssignment,
  removeAssignment,
  getWorkloadReport,
  getFacultyWorkload,
} from "@/lib/api/faculty";
import type {
  FacultyCreatePayload,
  FacultyUpdatePayload,
  SubjectCreatePayload,
  SubjectUpdatePayload,
  AssignmentCreatePayload,
} from "@/types/faculty";

// ── Cache keys ─────────────────────────────────────────────────────────────

const KEYS = {
  facultyList:    (params?: object) => ["faculty", "list", params] as const,
  facultyDetail:  (id: string)      => ["faculty", "detail", id] as const,
  subjectList:    (params?: object) => ["subjects", "list", params] as const,
  assignmentList: (params?: object) => ["assignments", "list", params] as const,
  workloadAll:    ()                => ["faculty", "workload"] as const,
  workloadOne:    (id: string)      => ["faculty", "workload", id] as const,
};

// ── Faculty hooks ──────────────────────────────────────────────────────────

export function useFacultyList(params?: { dept_id?: string; active_only?: boolean }) {
  return useQuery({
    queryKey: KEYS.facultyList(params),
    queryFn:  () => listFaculty(params),
  });
}

export function useFaculty(id: string | undefined) {
  return useQuery({
    queryKey: KEYS.facultyDetail(id ?? ""),
    queryFn:  () => getFaculty(id as string),
    enabled:  Boolean(id),
  });
}

export function useCreateFaculty() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: FacultyCreatePayload) => createFaculty(payload),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["faculty", "list"] });
      qc.invalidateQueries({ queryKey: ["faculty", "workload"] });
    },
  });
}

export function useUpdateFaculty(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: FacultyUpdatePayload) => updateFaculty(id, payload),
    onSuccess: (updated) => {
      qc.setQueryData(KEYS.facultyDetail(id), updated);
      qc.invalidateQueries({ queryKey: ["faculty", "list"] });
    },
  });
}

export function useDeactivateFaculty() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => deactivateFaculty(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["faculty", "list"] });
      qc.invalidateQueries({ queryKey: ["faculty", "workload"] });
    },
  });
}

// ── Subject hooks ──────────────────────────────────────────────────────────

export function useSubjectList(params?: {
  course_id?: string;
  semester_number?: number;
  active_only?: boolean;
}) {
  return useQuery({
    queryKey: KEYS.subjectList(params),
    queryFn:  () => listSubjects(params),
  });
}

export function useCreateSubject() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: SubjectCreatePayload) => createSubject(payload),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["subjects", "list"] });
    },
  });
}

export function useUpdateSubject(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: SubjectUpdatePayload) => updateSubject(id, payload),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["subjects", "list"] });
    },
  });
}

export function useDeactivateSubject() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => deactivateSubject(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["subjects", "list"] });
    },
  });
}

// ── Assignment hooks ───────────────────────────────────────────────────────

export function useAssignmentList(params?: {
  faculty_id?: string;
  subject_id?: string;
  semester_id?: string;
  batch_id?: string;
}) {
  return useQuery({
    queryKey: KEYS.assignmentList(params),
    queryFn:  () => listAssignments(params),
  });
}

export function useCreateAssignment() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: AssignmentCreatePayload) => createAssignment(payload),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["assignments", "list"] });
      qc.invalidateQueries({ queryKey: ["faculty", "workload"] });
    },
  });
}

export function useRemoveAssignment() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => removeAssignment(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["assignments", "list"] });
      qc.invalidateQueries({ queryKey: ["faculty", "workload"] });
    },
  });
}

// ── Workload hooks ─────────────────────────────────────────────────────────

export function useWorkloadReport() {
  return useQuery({
    queryKey: KEYS.workloadAll(),
    queryFn:  getWorkloadReport,
  });
}

export function useFacultyWorkload(id: string | undefined) {
  return useQuery({
    queryKey: KEYS.workloadOne(id ?? ""),
    queryFn:  () => getFacultyWorkload(id as string),
    enabled:  Boolean(id),
  });
}