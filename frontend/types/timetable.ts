/**
 * types/timetable.ts
 * ──────────────────
 * TypeScript interfaces mirroring app/schemas/timetable.py exactly.
 */

export type DayOfWeek =
  | "monday"
  | "tuesday"
  | "wednesday"
  | "thursday"
  | "friday"
  | "saturday";

export type RoomType =
  | "lecture_hall"
  | "lab"
  | "seminar_hall"
  | "tutorial_room";

// ── Classroom ──────────────────────────────────────────────────────────────

export interface Classroom {
  id: string;
  room_number: string;
  building: string;
  floor_number: number | null;
  capacity: number;
  room_type: RoomType;
  has_projector: boolean;
  has_ac: boolean;
  is_active: boolean;
  created_at: string;
}

export interface ClassroomCreatePayload {
  room_number: string;
  building: string;
  floor_number?: number | null;
  capacity: number;
  room_type?: RoomType;
  has_projector?: boolean;
  has_ac?: boolean;
}

// ── Timetable Slot ─────────────────────────────────────────────────────────

/** Raw slot returned right after create/update */
export interface TimetableSlot {
  id: string;
  semester_id: string;
  batch_id: string;
  subject_id: string;
  faculty_id: string;
  classroom_id: string;
  day_of_week: DayOfWeek;
  slot_start: string; // "HH:MM:SS"
  slot_end: string;
  is_active: boolean;
  created_by: string | null;
  created_at: string;
}

/** Enriched slot from GET /timetable (joined names) */
export interface TimetableSlotDetail {
  id: string;
  day_of_week: DayOfWeek;
  slot_start: string;
  slot_end: string;
  subject_id: string;
  subject_code: string;
  subject_name: string;
  faculty_id: string;
  faculty_name: string;
  classroom_id: string;
  room_number: string;
  batch_id: string;
  batch_name: string;
}

export interface TimetableSlotCreatePayload {
  semester_id: string;
  batch_id: string;
  subject_id: string;
  faculty_id: string;
  classroom_id: string;
  day_of_week: DayOfWeek;
  slot_start: string;
  slot_end: string;
  created_by?: string | null;
}

export interface TimetableSlotUpdatePayload {
  classroom_id?: string;
  faculty_id?: string;
  day_of_week?: DayOfWeek;
  slot_start?: string;
  slot_end?: string;
}

// ── Conflict detection ─────────────────────────────────────────────────────

export interface ConflictDetail {
  conflict_type: "faculty" | "room" | "batch";
  message: string;
  conflicting_slot_id: string;
  conflicting_subject: string | null;
}

export interface ConflictCheckResult {
  has_conflict: boolean;
  conflicts: ConflictDetail[];
}

// ── API wrapper ────────────────────────────────────────────────────────────

export interface ApiSuccessResponse<T> {
  success: true;
  message: string;
  data: T;
}

export interface ApiErrorResponse {
  success: false;
  error: string;
  detail?: unknown;
}

// ── Display helpers ────────────────────────────────────────────────────────

export const DAY_LABELS: Record<DayOfWeek, string> = {
  monday: "Monday",
  tuesday: "Tuesday",
  wednesday: "Wednesday",
  thursday: "Thursday",
  friday: "Friday",
  saturday: "Saturday",
};

export const DAYS_ORDER: DayOfWeek[] = [
  "monday",
  "tuesday",
  "wednesday",
  "thursday",
  "friday",
  "saturday",
];

export const ROOM_TYPE_LABELS: Record<RoomType, string> = {
  lecture_hall: "Lecture Hall",
  lab: "Lab",
  seminar_hall: "Seminar Hall",
  tutorial_room: "Tutorial Room",
};

export const CONFLICT_TYPE_LABELS: Record<string, string> = {
  faculty: "Faculty Conflict",
  room: "Room Conflict",
  batch: "Batch Conflict",
};

/** Preset time slots commonly used in colleges */
export const PRESET_TIME_SLOTS: { label: string; start: string; end: string }[] = [
  { label: "1st Period", start: "08:00", end: "09:00" },
  { label: "2nd Period", start: "09:00", end: "10:00" },
  { label: "3rd Period", start: "10:00", end: "11:00" },
  { label: "Break",      start: "11:00", end: "11:15" },
  { label: "4th Period", start: "11:15", end: "12:15" },
  { label: "5th Period", start: "12:15", end: "13:15" },
  { label: "Lunch",      start: "13:15", end: "14:00" },
  { label: "6th Period", start: "14:00", end: "15:00" },
  { label: "7th Period", start: "15:00", end: "16:00" },
  { label: "8th Period", start: "16:00", end: "17:00" },
];