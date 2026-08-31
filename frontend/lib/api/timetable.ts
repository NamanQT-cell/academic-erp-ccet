/**
 * lib/api/timetable.ts
 * ─────────────────────
 * Typed wrapper functions for every Timetable endpoint.
 * Matches the pattern in lib/api/students.ts exactly —
 * uses apiClient from ./client, returns unwrapped data, throws ApiError.
 */

import { apiClient } from "./client";
import type {
  Classroom,
  ClassroomCreatePayload,
  TimetableSlot,
  TimetableSlotCreatePayload,
  TimetableSlotDetail,
  TimetableSlotUpdatePayload,
  DayOfWeek,
} from "@/types/timetable";

// ── Classrooms ─────────────────────────────────────────────────────────────

/** POST /timetable/classrooms */
export async function createClassroom(
  payload: ClassroomCreatePayload
): Promise<Classroom> {
  const res = await apiClient.post("/timetable/classrooms", payload);
  return res.data as Classroom;
}

/** GET /timetable/classrooms */
export async function listClassrooms(activeOnly = true): Promise<Classroom[]> {
  const res = await apiClient.get("/timetable/classrooms", {
    params: { active_only: activeOnly },
  });
  return res.data as Classroom[];
}

// ── Timetable Slots ────────────────────────────────────────────────────────

export interface GetTimetableParams {
  semester_id?: string;
  batch_id?: string;
  day_of_week?: DayOfWeek;
}

/** GET /timetable — full schedule, filterable */
export async function getTimetable(
  params: GetTimetableParams = {}
): Promise<TimetableSlotDetail[]> {
  const res = await apiClient.get("/timetable", { params });
  return res.data as TimetableSlotDetail[];
}

/** GET /timetable/department/{dept_id} */
export async function getDepartmentTimetable(
  deptId: string
): Promise<TimetableSlotDetail[]> {
  const res = await apiClient.get(`/timetable/department/${deptId}`);
  return res.data as TimetableSlotDetail[];
}

/** GET /timetable/faculty/{faculty_id} */
export async function getFacultyTimetable(
  facultyId: string
): Promise<TimetableSlotDetail[]> {
  const res = await apiClient.get(`/timetable/faculty/${facultyId}`);
  return res.data as TimetableSlotDetail[];
}

/** GET /timetable/classroom/{classroom_id} */
export async function getClassroomTimetable(
  classroomId: string
): Promise<TimetableSlotDetail[]> {
  const res = await apiClient.get(`/timetable/classroom/${classroomId}`);
  return res.data as TimetableSlotDetail[];
}

/** POST /timetable/slots — creates a slot, backend runs conflict detection */
export async function createSlot(
  payload: TimetableSlotCreatePayload
): Promise<TimetableSlot> {
  const res = await apiClient.post("/timetable/slots", payload);
  return res.data as TimetableSlot;
}

/** PUT /timetable/slots/{id} — updates a slot, re-runs conflict detection */
export async function updateSlot(
  slotId: string,
  payload: TimetableSlotUpdatePayload
): Promise<TimetableSlot> {
  const res = await apiClient.put(`/timetable/slots/${slotId}`, payload);
  return res.data as TimetableSlot;
}

/** DELETE /timetable/slots/{id} — soft-delete (sets is_active = false) */
export async function deactivateSlot(slotId: string): Promise<void> {
  await apiClient.delete(`/timetable/slots/${slotId}`);
}