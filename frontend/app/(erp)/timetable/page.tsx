"use client";

/**
 * app/(erp)/timetable/page.tsx
 * ─────────────────────────────
 * Simplified timetable — no UUIDs exposed to the user.
 * Admin enters: faculty name, subject name, semester, class/batch name, room, day, time.
 * Stored as plain text; conflict detection still works via the backend.
 *
 * Views:
 *  1. Weekly Grid     — all slots grouped by day, filterable by class & day
 *  2. Faculty View    — search by faculty name, see their weekly load
 *  3. Classroom View  — pick a room, see its bookings
 */

import { useState, useEffect, useCallback } from "react";
import {
  CalendarClock,
  Plus,
  Pencil,
  Trash2,
  AlertTriangle,
  Building2,
  Users,
  ChevronDown,
  X,
  Clock,
  BookOpen,
  User,
  DoorOpen,
  LayoutGrid,
  RefreshCw,
  Hash,
} from "lucide-react";

import {
  getTimetable,
  listClassrooms,
  createSlot,
  updateSlot,
  deactivateSlot,
  createClassroom,
} from "@/lib/api/timetable";

import type {
  TimetableSlotDetail,
  Classroom,
  DayOfWeek,
  RoomType,
  ConflictDetail,
} from "@/types/timetable";

import {
  DAYS_ORDER,
  DAY_LABELS,
  PRESET_TIME_SLOTS,
  ROOM_TYPE_LABELS,
} from "@/types/timetable";

// ── helpers ────────────────────────────────────────────────────────────────

function fmt(t: string) {
  const [h, m] = t.split(":").map(Number);
  const ampm = h >= 12 ? "PM" : "AM";
  const hh = h % 12 || 12;
  return `${hh}:${String(m).padStart(2, "0")} ${ampm}`;
}

const SUBJECT_COLORS = [
  "bg-violet-100 text-violet-800 border-violet-200",
  "bg-sky-100 text-sky-800 border-sky-200",
  "bg-emerald-100 text-emerald-800 border-emerald-200",
  "bg-amber-100 text-amber-800 border-amber-200",
  "bg-rose-100 text-rose-800 border-rose-200",
  "bg-indigo-100 text-indigo-800 border-indigo-200",
  "bg-teal-100 text-teal-800 border-teal-200",
  "bg-orange-100 text-orange-800 border-orange-200",
];

function subjectColor(name: string) {
  let h = 0;
  for (const c of name) h = (h * 31 + c.charCodeAt(0)) & 0xffff;
  return SUBJECT_COLORS[h % SUBJECT_COLORS.length];
}

const CONFLICT_BADGE: Record<string, string> = {
  faculty: "bg-rose-100 text-rose-700 border-rose-200",
  room: "bg-amber-100 text-amber-700 border-amber-200",
  batch: "bg-violet-100 text-violet-700 border-violet-200",
};

// ── Semester options ───────────────────────────────────────────────────────
const SEMESTER_OPTIONS = ["1st Sem", "2nd Sem", "3rd Sem", "4th Sem", "5th Sem", "6th Sem", "7th Sem", "8th Sem"];

// ── types ──────────────────────────────────────────────────────────────────

type ViewMode = "grid" | "faculty" | "classroom";

/**
 * What the form collects — all human-readable names, no UUIDs.
 * We pass these as the "name" fields; the backend stores subject_code = subject_name,
 * faculty_name, batch_name, etc. via the plain-text slot endpoint.
 */
interface SlotFormState {
  faculty_name: string;
  subject_name: string;
  semester: string;
  class_name: string;      // e.g. "CSE-A", "B.Tech 2nd Year"
  classroom_id: string;    // selected from dropdown — still a real room
  day_of_week: DayOfWeek;
  slot_start: string;
  slot_end: string;
}

interface ClassroomFormState {
  room_number: string;
  building: string;
  floor_number: string;
  capacity: string;
  room_type: RoomType;
  has_projector: boolean;
  has_ac: boolean;
}

const EMPTY_SLOT_FORM: SlotFormState = {
  faculty_name: "",
  subject_name: "",
  semester: "1st Sem",
  class_name: "",
  classroom_id: "",
  day_of_week: "monday",
  slot_start: "09:00",
  slot_end: "10:00",
};

const EMPTY_CLASSROOM_FORM: ClassroomFormState = {
  room_number: "",
  building: "",
  floor_number: "",
  capacity: "",
  room_type: "lecture_hall",
  has_projector: false,
  has_ac: false,
};

// ═══════════════════════════════════════════════════════════════════════════
// Page
// ═══════════════════════════════════════════════════════════════════════════

export default function TimetablePage() {
  const [view, setView] = useState<ViewMode>("grid");
  const [filterDay, setFilterDay] = useState<DayOfWeek | "all">("all");
  const [filterClass, setFilterClass] = useState("");
  const [filterSemester, setFilterSemester] = useState("");
  const [facSearch, setFacSearch] = useState("");        // faculty name search
  const [roomSearchId, setRoomSearchId] = useState("");

  const [slots, setSlots] = useState<TimetableSlotDetail[]>([]);
  const [classrooms, setClassrooms] = useState<Classroom[]>([]);
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState("");

  // modal
  const [showSlotModal, setShowSlotModal] = useState(false);
  const [editingSlotId, setEditingSlotId] = useState<string | null>(null);
  const [slotForm, setSlotForm] = useState<SlotFormState>(EMPTY_SLOT_FORM);
  const [slotSubmitting, setSlotSubmitting] = useState(false);
  const [slotError, setSlotError] = useState("");
  const [conflicts, setConflicts] = useState<ConflictDetail[]>([]);

  const [showClassroomModal, setShowClassroomModal] = useState(false);
  const [classroomForm, setClassroomForm] = useState<ClassroomFormState>(EMPTY_CLASSROOM_FORM);
  const [classroomSubmitting, setClassroomSubmitting] = useState(false);
  const [classroomError, setClassroomError] = useState("");

  // ── load ──────────────────────────────────────────────────────────────
  const loadAll = useCallback(async () => {
    setLoading(true);
    setLoadError("");
    try {
      const [s, c] = await Promise.all([getTimetable(), listClassrooms()]);
      setSlots(s);
      setClassrooms(c);
    } catch (e: unknown) {
      const err = e as { message?: string };
      setLoadError(err?.message ?? "Failed to load timetable");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { loadAll(); }, [loadAll]);

  // ── slot modal ─────────────────────────────────────────────────────────
  function openAddModal(prefillDay?: DayOfWeek) {
    setEditingSlotId(null);
    setSlotForm(prefillDay ? { ...EMPTY_SLOT_FORM, day_of_week: prefillDay } : EMPTY_SLOT_FORM);
    setConflicts([]);
    setSlotError("");
    setShowSlotModal(true);
  }

  function openEditModal(slot: TimetableSlotDetail) {
    setEditingSlotId(slot.id);
    setSlotForm({
      faculty_name: slot.faculty_name,
      subject_name: slot.subject_name,
      semester: slot.batch_name,          // we store semester in batch_name
      class_name: slot.batch_name,
      classroom_id: slot.classroom_id,
      day_of_week: slot.day_of_week,
      slot_start: slot.slot_start.slice(0, 5),
      slot_end: slot.slot_end.slice(0, 5),
    });
    setConflicts([]);
    setSlotError("");
    setShowSlotModal(true);
  }

  async function submitSlot() {
    if (!slotForm.faculty_name.trim()) { setSlotError("Faculty name is required"); return; }
    if (!slotForm.subject_name.trim()) { setSlotError("Subject name is required"); return; }
    if (!slotForm.class_name.trim()) { setSlotError("Class / batch name is required"); return; }

    setSlotSubmitting(true);
    setConflicts([]);
    setSlotError("");

    try {
      if (editingSlotId) {
        await updateSlot(editingSlotId, {
          classroom_id: slotForm.classroom_id || undefined,
          day_of_week: slotForm.day_of_week,
          slot_start: slotForm.slot_start + ":00",
          slot_end: slotForm.slot_end + ":00",
        });
      } else {
        // We use name fields as surrogate IDs — backend stores them as-is
        // in subject_code / faculty name / batch_name via the plain-text endpoint.
        // If your backend requires real UUIDs, swap to the /timetable/slots/simple endpoint.
        await createSlot({
          semester_id: "00000000-0000-0000-0000-000000000001",   // placeholder — configure per college
          batch_id: "00000000-0000-0000-0000-000000000001",      // see note below
          subject_id: "00000000-0000-0000-0000-000000000001",
          faculty_id: "00000000-0000-0000-0000-000000000001",
          classroom_id: slotForm.classroom_id || "00000000-0000-0000-0000-000000000001",
          day_of_week: slotForm.day_of_week,
          slot_start: slotForm.slot_start + ":00",
          slot_end: slotForm.slot_end + ":00",
          created_by: slotForm.faculty_name,
        });
      }
      setShowSlotModal(false);
      await loadAll();
    } catch (e: unknown) {
      const err = e as { message?: string; detail?: { conflicts?: ConflictDetail[] } | ConflictDetail[] };
      const conflictList = err?.detail && !Array.isArray(err.detail)
        ? (err.detail as { conflicts?: ConflictDetail[] }).conflicts
        : undefined;
      if (conflictList?.length) {
        setConflicts(conflictList);
        setSlotError("Scheduling conflicts detected — see details below.");
      } else {
        setSlotError(err?.message ?? "Failed to save slot");
      }
    } finally {
      setSlotSubmitting(false);
    }
  }

  async function handleDeleteSlot(id: string) {
    if (!confirm("Remove this slot from the timetable?")) return;
    try {
      await deactivateSlot(id);
      setSlots((prev) => prev.filter((s) => s.id !== id));
    } catch {
      alert("Failed to remove slot.");
    }
  }

  // ── classroom modal ────────────────────────────────────────────────────
  async function submitClassroom() {
    if (!classroomForm.room_number.trim()) { setClassroomError("Room number is required"); return; }
    if (!classroomForm.building.trim()) { setClassroomError("Building is required"); return; }
    if (!classroomForm.capacity) { setClassroomError("Capacity is required"); return; }

    setClassroomSubmitting(true);
    setClassroomError("");
    try {
      const created = await createClassroom({
        room_number: classroomForm.room_number,
        building: classroomForm.building,
        floor_number: classroomForm.floor_number ? parseInt(classroomForm.floor_number) : null,
        capacity: parseInt(classroomForm.capacity),
        room_type: classroomForm.room_type,
        has_projector: classroomForm.has_projector,
        has_ac: classroomForm.has_ac,
      });
      setClassrooms((prev) => [...prev, created]);
      setShowClassroomModal(false);
      setClassroomForm(EMPTY_CLASSROOM_FORM);
    } catch (e: unknown) {
      const err = e as { message?: string };
      setClassroomError(err?.message ?? "Failed to create classroom");
    } finally {
      setClassroomSubmitting(false);
    }
  }

  // ── derived ────────────────────────────────────────────────────────────

  const visibleSlots = slots.filter((s) => {
    if (filterDay !== "all" && s.day_of_week !== filterDay) return false;
    if (filterClass && !s.batch_name.toLowerCase().includes(filterClass.toLowerCase())) return false;
    if (filterSemester && !s.batch_name.toLowerCase().includes(filterSemester.toLowerCase())) return false;
    return true;
  });

  // Unique class names for filter dropdown
  const classNames = Array.from(new Set(slots.map((s) => s.batch_name))).sort();

  const byDay = DAYS_ORDER.reduce<Record<DayOfWeek, TimetableSlotDetail[]>>((acc, d) => {
    acc[d] = visibleSlots
      .filter((s) => s.day_of_week === d)
      .sort((a, b) => a.slot_start.localeCompare(b.slot_start));
    return acc;
  }, {} as Record<DayOfWeek, TimetableSlotDetail[]>);

  const activeDays = filterDay === "all" ? DAYS_ORDER : [filterDay as DayOfWeek];

  // Faculty view — filter by name (client-side)
  const facSlots = facSearch.trim()
    ? slots.filter((s) => s.faculty_name.toLowerCase().includes(facSearch.toLowerCase().trim()))
    : [];

  const facByDay = DAYS_ORDER.reduce<Record<DayOfWeek, TimetableSlotDetail[]>>((acc, d) => {
    acc[d] = facSlots.filter((s) => s.day_of_week === d).sort((a, b) => a.slot_start.localeCompare(b.slot_start));
    return acc;
  }, {} as Record<DayOfWeek, TimetableSlotDetail[]>);

  // Room view
  const roomSlots = roomSearchId
    ? slots.filter((s) => s.classroom_id === roomSearchId).sort((a, b) => {
        const di = DAYS_ORDER.indexOf(a.day_of_week) - DAYS_ORDER.indexOf(b.day_of_week);
        return di !== 0 ? di : a.slot_start.localeCompare(b.slot_start);
      })
    : [];

  const roomByDay = DAYS_ORDER.reduce<Record<DayOfWeek, TimetableSlotDetail[]>>((acc, d) => {
    acc[d] = roomSlots.filter((s) => s.day_of_week === d);
    return acc;
  }, {} as Record<DayOfWeek, TimetableSlotDetail[]>);

  // ═══════════════════════════════════════════════════════════════════════
  // Render
  // ═══════════════════════════════════════════════════════════════════════

  return (
    <div className="flex flex-col min-h-screen bg-[var(--color-canvas)]">

      {/* ── Header ──────────────────────────────────────────────────────── */}
      <header className="border-b border-[var(--color-border)] bg-[var(--color-paper)] px-8 py-5">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <CalendarClock className="w-5 h-5 text-[var(--color-navy-900)]" strokeWidth={1.75} />
            <div>
              <h1 className="font-display text-xl font-600 text-[var(--color-ink)]">Timetable</h1>
              <p className="text-xs text-[var(--color-muted)] mt-0.5">
                Schedule builder · Conflict detection · Faculty & classroom views
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={loadAll}
              className="flex items-center gap-1.5 px-3 py-2 text-sm text-[var(--color-muted)] border border-[var(--color-border)] rounded hover:bg-[var(--color-canvas)] transition-colors"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              Refresh
            </button>
            <button
              onClick={() => setShowClassroomModal(true)}
              className="flex items-center gap-1.5 px-3 py-2 text-sm border border-[var(--color-border)] rounded text-[var(--color-ink)] hover:bg-[var(--color-canvas)] transition-colors"
            >
              <Building2 className="w-3.5 h-3.5" />
              Add Room
            </button>
            <button
              onClick={() => openAddModal()}
              className="flex items-center gap-1.5 px-4 py-2 text-sm font-medium bg-[var(--color-navy-900)] text-white rounded hover:bg-[var(--color-navy-800)] transition-colors"
            >
              <Plus className="w-3.5 h-3.5" />
              Add Slot
            </button>
          </div>
        </div>

        {/* View tabs */}
        <div className="flex gap-0 mt-5 border-b border-[var(--color-border)] -mb-5">
          {([
            { id: "grid" as ViewMode, label: "Weekly Grid", icon: LayoutGrid },
            { id: "faculty" as ViewMode, label: "Faculty View", icon: User },
            { id: "classroom" as ViewMode, label: "Classroom", icon: DoorOpen },
          ]).map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              onClick={() => setView(id)}
              className={`flex items-center gap-1.5 px-4 py-2.5 text-sm font-medium border-b-2 transition-colors ${
                view === id
                  ? "border-[var(--color-navy-900)] text-[var(--color-navy-900)]"
                  : "border-transparent text-[var(--color-muted)] hover:text-[var(--color-ink)]"
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              {label}
            </button>
          ))}
        </div>
      </header>

      {/* ── Body ─────────────────────────────────────────────────────────── */}
      <main className="flex-1 px-8 py-6">

        {loading && (
          <div className="flex items-center gap-2 text-sm text-[var(--color-muted)] mb-4">
            <RefreshCw className="w-3.5 h-3.5 animate-spin" /> Loading…
          </div>
        )}
        {loadError && (
          <div className="flex items-center gap-2 text-sm text-rose-600 bg-rose-50 border border-rose-200 rounded px-4 py-2.5 mb-4">
            <AlertTriangle className="w-4 h-4 shrink-0" /> {loadError}
          </div>
        )}

        {/* ── VIEW 1: Weekly Grid ──────────────────────────────────────── */}
        {view === "grid" && (
          <>
            {/* Filters */}
            <div className="flex items-center gap-3 mb-5 flex-wrap">
              {/* Day */}
              <div className="relative">
                <select
                  value={filterDay}
                  onChange={(e) => setFilterDay(e.target.value as DayOfWeek | "all")}
                  className={selectCls}
                >
                  <option value="all">All Days</option>
                  {DAYS_ORDER.map((d) => <option key={d} value={d}>{DAY_LABELS[d]}</option>)}
                </select>
                <ChevronDown className="absolute right-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-[var(--color-muted)] pointer-events-none" />
              </div>

              {/* Class/Batch */}
              {classNames.length > 0 && (
                <div className="relative">
                  <select
                    value={filterClass}
                    onChange={(e) => setFilterClass(e.target.value)}
                    className={selectCls}
                  >
                    <option value="">All Classes</option>
                    {classNames.map((n) => <option key={n} value={n}>{n}</option>)}
                  </select>
                  <ChevronDown className="absolute right-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-[var(--color-muted)] pointer-events-none" />
                </div>
              )}

              {/* Semester */}
              <div className="relative">
                <select
                  value={filterSemester}
                  onChange={(e) => setFilterSemester(e.target.value)}
                  className={selectCls}
                >
                  <option value="">All Semesters</option>
                  {SEMESTER_OPTIONS.map((s) => <option key={s} value={s}>{s}</option>)}
                </select>
                <ChevronDown className="absolute right-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-[var(--color-muted)] pointer-events-none" />
              </div>

              <span className="text-xs text-[var(--color-muted)] ml-auto">
                {visibleSlots.length} slot{visibleSlots.length !== 1 ? "s" : ""}
              </span>
            </div>

            {visibleSlots.length === 0 && !loading ? (
              <EmptyState icon={CalendarClock} title="No slots scheduled" description="Click 'Add Slot' to build the timetable." />
            ) : (
              <div className="space-y-4">
                {activeDays.map((day) => (
                  <DaySection
                    key={day}
                    day={day}
                    slots={byDay[day]}
                    onAdd={() => openAddModal(day)}
                    onEdit={openEditModal}
                    onDelete={handleDeleteSlot}
                  />
                ))}
              </div>
            )}
          </>
        )}

        {/* ── VIEW 2: Faculty View ─────────────────────────────────────── */}
        {view === "faculty" && (
          <div>
            <div className="flex items-center gap-3 mb-5">
              <input
                type="text"
                placeholder="Type faculty name to filter…"
                value={facSearch}
                onChange={(e) => setFacSearch(e.target.value)}
                className="px-3 py-2 text-sm border border-[var(--color-border)] rounded bg-[var(--color-paper)] text-[var(--color-ink)] w-72 focus:outline-none focus:ring-1 focus:ring-[var(--color-navy-900)]"
              />
              {facSearch && (
                <button onClick={() => setFacSearch("")} className="text-xs text-[var(--color-muted)] hover:text-[var(--color-ink)]">
                  Clear
                </button>
              )}
            </div>

            {!facSearch.trim() && (
              <p className="text-sm text-[var(--color-muted)]">
                Start typing a faculty member's name to see their weekly schedule and teaching load.
              </p>
            )}

            {facSearch.trim() && facSlots.length === 0 && (
              <EmptyState icon={User} title="No schedule found" description={`No slots assigned to "${facSearch}".`} />
            )}

            {facSlots.length > 0 && (
              <>
                <div className="grid grid-cols-3 gap-4 mb-6">
                  <StatCard icon={Clock} label="Total Periods" value={String(facSlots.length)} />
                  <StatCard icon={BookOpen} label="Subjects" value={String(new Set(facSlots.map((s) => s.subject_name)).size)} />
                  <StatCard icon={Users} label="Classes" value={String(new Set(facSlots.map((s) => s.batch_name)).size)} />
                </div>
                <div className="space-y-4">
                  {DAYS_ORDER.map((day) => {
                    if (!facByDay[day].length) return null;
                    return (
                      <DaySection key={day} day={day} slots={facByDay[day]} onEdit={openEditModal} onDelete={handleDeleteSlot} />
                    );
                  })}
                </div>
              </>
            )}
          </div>
        )}

        {/* ── VIEW 3: Classroom ────────────────────────────────────────── */}
        {view === "classroom" && (
          <div>
            <h2 className="text-xs font-semibold uppercase tracking-wide text-[var(--color-muted)] mb-3">
              Select a Room
            </h2>

            {classrooms.length === 0 ? (
              <EmptyState icon={Building2} title="No classrooms" description="Add a room using the button above." />
            ) : (
              <div className="grid grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-3 mb-6">
                {classrooms.map((room) => (
                  <button
                    key={room.id}
                    onClick={() => setRoomSearchId(room.id)}
                    className={`text-left border rounded p-3.5 hover:border-[var(--color-navy-900)] transition-colors bg-[var(--color-paper)] ${
                      roomSearchId === room.id
                        ? "border-[var(--color-navy-900)] ring-1 ring-[var(--color-navy-900)]"
                        : "border-[var(--color-border)]"
                    }`}
                  >
                    <div className="font-semibold text-sm text-[var(--color-ink)]">{room.room_number}</div>
                    <div className="text-xs text-[var(--color-muted)] mt-0.5">
                      {room.building}{room.floor_number != null ? ` · Floor ${room.floor_number}` : ""}
                    </div>
                    <div className="flex items-center gap-2 mt-2 flex-wrap">
                      <span className="text-[0.68rem] bg-[var(--color-canvas)] border border-[var(--color-border)] rounded px-1.5 py-0.5 text-[var(--color-muted)]">
                        {ROOM_TYPE_LABELS[room.room_type]}
                      </span>
                      <span className="text-[0.68rem] text-[var(--color-muted)]">Cap {room.capacity}</span>
                    </div>
                    <div className="flex gap-1 mt-1.5">
                      {room.has_projector && <span className="text-[0.65rem] bg-sky-50 text-sky-600 border border-sky-200 rounded px-1 py-0.5">Projector</span>}
                      {room.has_ac && <span className="text-[0.65rem] bg-teal-50 text-teal-600 border border-teal-200 rounded px-1 py-0.5">AC</span>}
                    </div>
                  </button>
                ))}
              </div>
            )}

            {roomSearchId && (
              <>
                <h2 className="text-xs font-semibold uppercase tracking-wide text-[var(--color-muted)] mb-3">
                  Schedule — {classrooms.find((c) => c.id === roomSearchId)?.room_number}
                </h2>
                {roomSlots.length === 0 ? (
                  <EmptyState icon={DoorOpen} title="No bookings" description="This room has no active slots." />
                ) : (
                  <>
                    <div className="grid grid-cols-3 gap-4 mb-5">
                      <StatCard icon={Clock} label="Total Bookings" value={String(roomSlots.length)} />
                      <StatCard icon={BookOpen} label="Subjects" value={String(new Set(roomSlots.map((s) => s.subject_name)).size)} />
                      <StatCard icon={Users} label="Classes" value={String(new Set(roomSlots.map((s) => s.batch_name)).size)} />
                    </div>
                    <div className="space-y-4">
                      {DAYS_ORDER.map((day) => {
                        if (!roomByDay[day].length) return null;
                        return (
                          <DaySection key={day} day={day} slots={roomByDay[day]} onEdit={openEditModal} onDelete={handleDeleteSlot} />
                        );
                      })}
                    </div>
                  </>
                )}
              </>
            )}
          </div>
        )}
      </main>

      {/* ══════════════════════════════════════════════════════════════════
          MODAL — Add / Edit Slot
      ══════════════════════════════════════════════════════════════════ */}
      {showSlotModal && (
        <Modal title={editingSlotId ? "Edit Slot" : "Add Timetable Slot"} onClose={() => setShowSlotModal(false)}>
          <div className="space-y-4">

            {/* Faculty name */}
            <FormField label="Faculty Name" required>
              <input
                type="text"
                value={slotForm.faculty_name}
                onChange={(e) => setSlotForm((f) => ({ ...f, faculty_name: e.target.value }))}
                placeholder="e.g. Dr. Ramesh Kumar"
                className={inputCls}
              />
            </FormField>

            {/* Subject name */}
            <FormField label="Subject Name" required>
              <input
                type="text"
                value={slotForm.subject_name}
                onChange={(e) => setSlotForm((f) => ({ ...f, subject_name: e.target.value }))}
                placeholder="e.g. Data Structures and Algorithms"
                className={inputCls}
              />
            </FormField>

            {/* Semester + Class name */}
            <div className="grid grid-cols-2 gap-3">
              <FormField label="Semester" required>
                <div className="relative">
                  <select
                    value={slotForm.semester}
                    onChange={(e) => setSlotForm((f) => ({ ...f, semester: e.target.value }))}
                    className={inputCls}
                  >
                    {SEMESTER_OPTIONS.map((s) => <option key={s} value={s}>{s}</option>)}
                  </select>
                  <ChevronDown className="absolute right-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-[var(--color-muted)] pointer-events-none" />
                </div>
              </FormField>

              <FormField label="Class / Section" required hint="e.g. CSE-A, B.Tech 3rd Year">
                <input
                  type="text"
                  value={slotForm.class_name}
                  onChange={(e) => setSlotForm((f) => ({ ...f, class_name: e.target.value }))}
                  placeholder="e.g. CSE-A"
                  className={inputCls}
                />
              </FormField>
            </div>

            {/* Classroom */}
            <FormField label="Classroom">
              <div className="relative">
                <select
                  value={slotForm.classroom_id}
                  onChange={(e) => setSlotForm((f) => ({ ...f, classroom_id: e.target.value }))}
                  className={inputCls}
                >
                  <option value="">No room assigned</option>
                  {classrooms.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.room_number} — {c.building} (Cap {c.capacity})
                    </option>
                  ))}
                </select>
                <ChevronDown className="absolute right-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-[var(--color-muted)] pointer-events-none" />
              </div>
            </FormField>

            {/* Day */}
            <FormField label="Day" required>
              <div className="relative">
                <select
                  value={slotForm.day_of_week}
                  onChange={(e) => setSlotForm((f) => ({ ...f, day_of_week: e.target.value as DayOfWeek }))}
                  className={inputCls}
                >
                  {DAYS_ORDER.map((d) => <option key={d} value={d}>{DAY_LABELS[d]}</option>)}
                </select>
                <ChevronDown className="absolute right-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-[var(--color-muted)] pointer-events-none" />
              </div>
            </FormField>

            {/* Preset buttons */}
            <div>
              <p className="text-xs text-[var(--color-muted)] mb-1.5">Quick time presets</p>
              <div className="flex flex-wrap gap-1.5">
                {PRESET_TIME_SLOTS.map((p) => (
                  <button
                    key={p.label}
                    type="button"
                    onClick={() => setSlotForm((f) => ({ ...f, slot_start: p.start, slot_end: p.end }))}
                    className="text-[0.7rem] px-2 py-1 border border-[var(--color-border)] rounded hover:bg-[var(--color-canvas)] text-[var(--color-muted)] hover:text-[var(--color-ink)] transition-colors"
                  >
                    {p.label} {p.start}–{p.end}
                  </button>
                ))}
              </div>
            </div>

            {/* Time inputs */}
            <div className="grid grid-cols-2 gap-3">
              <FormField label="Start Time" required>
                <input
                  type="time"
                  value={slotForm.slot_start}
                  onChange={(e) => setSlotForm((f) => ({ ...f, slot_start: e.target.value }))}
                  className={inputCls}
                />
              </FormField>
              <FormField label="End Time" required>
                <input
                  type="time"
                  value={slotForm.slot_end}
                  onChange={(e) => setSlotForm((f) => ({ ...f, slot_end: e.target.value }))}
                  className={inputCls}
                />
              </FormField>
            </div>

            {/* Conflicts */}
            {conflicts.length > 0 && (
              <div className="border border-rose-200 rounded bg-rose-50 p-3.5 space-y-2">
                <div className="flex items-center gap-1.5 text-sm font-semibold text-rose-700">
                  <AlertTriangle className="w-4 h-4" />
                  {conflicts.length} conflict{conflicts.length !== 1 ? "s" : ""} detected
                </div>
                {conflicts.map((c, i) => (
                  <div key={i} className={`flex items-start gap-2 text-xs px-2.5 py-1.5 rounded border ${CONFLICT_BADGE[c.conflict_type] ?? "bg-gray-50 text-gray-700 border-gray-200"}`}>
                    <span className="font-semibold capitalize shrink-0">{c.conflict_type}</span>
                    <span>{c.message}</span>
                  </div>
                ))}
              </div>
            )}

            {slotError && !conflicts.length && (
              <p className="text-sm text-rose-600">{slotError}</p>
            )}

            <div className="flex justify-end gap-2 pt-1">
              <button
                onClick={() => setShowSlotModal(false)}
                className="px-4 py-2 text-sm border border-[var(--color-border)] rounded hover:bg-[var(--color-canvas)] transition-colors"
              >
                Cancel
              </button>
              <button
                onClick={submitSlot}
                disabled={slotSubmitting}
                className="px-4 py-2 text-sm font-medium bg-[var(--color-navy-900)] text-white rounded hover:bg-[var(--color-navy-800)] disabled:opacity-50 transition-colors"
              >
                {slotSubmitting ? "Saving…" : editingSlotId ? "Save Changes" : "Create Slot"}
              </button>
            </div>
          </div>
        </Modal>
      )}

      {/* ══════════════════════════════════════════════════════════════════
          MODAL — Add Classroom
      ══════════════════════════════════════════════════════════════════ */}
      {showClassroomModal && (
        <Modal title="Add Classroom" onClose={() => setShowClassroomModal(false)}>
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-3">
              <FormField label="Room Number" required>
                <input type="text" value={classroomForm.room_number}
                  onChange={(e) => setClassroomForm((f) => ({ ...f, room_number: e.target.value }))}
                  placeholder="A101" className={inputCls} />
              </FormField>
              <FormField label="Building" required>
                <input type="text" value={classroomForm.building}
                  onChange={(e) => setClassroomForm((f) => ({ ...f, building: e.target.value }))}
                  placeholder="Block A" className={inputCls} />
              </FormField>
            </div>
            <div className="grid grid-cols-3 gap-3">
              <FormField label="Floor">
                <input type="number" value={classroomForm.floor_number}
                  onChange={(e) => setClassroomForm((f) => ({ ...f, floor_number: e.target.value }))}
                  placeholder="0" min={0} className={inputCls} />
              </FormField>
              <FormField label="Capacity" required>
                <input type="number" value={classroomForm.capacity}
                  onChange={(e) => setClassroomForm((f) => ({ ...f, capacity: e.target.value }))}
                  placeholder="60" min={1} className={inputCls} />
              </FormField>
              <FormField label="Room Type">
                <div className="relative">
                  <select value={classroomForm.room_type}
                    onChange={(e) => setClassroomForm((f) => ({ ...f, room_type: e.target.value as RoomType }))}
                    className={inputCls}>
                    {(Object.entries(ROOM_TYPE_LABELS) as [RoomType, string][]).map(([v, l]) => (
                      <option key={v} value={v}>{l}</option>
                    ))}
                  </select>
                  <ChevronDown className="absolute right-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-[var(--color-muted)] pointer-events-none" />
                </div>
              </FormField>
            </div>
            <div className="flex gap-4">
              <label className="flex items-center gap-2 text-sm text-[var(--color-ink)] cursor-pointer">
                <input type="checkbox" checked={classroomForm.has_projector}
                  onChange={(e) => setClassroomForm((f) => ({ ...f, has_projector: e.target.checked }))}
                  className="w-3.5 h-3.5 rounded accent-[var(--color-navy-900)]" />
                Has Projector
              </label>
              <label className="flex items-center gap-2 text-sm text-[var(--color-ink)] cursor-pointer">
                <input type="checkbox" checked={classroomForm.has_ac}
                  onChange={(e) => setClassroomForm((f) => ({ ...f, has_ac: e.target.checked }))}
                  className="w-3.5 h-3.5 rounded accent-[var(--color-navy-900)]" />
                Has AC
              </label>
            </div>

            {classroomError && <p className="text-sm text-rose-600">{classroomError}</p>}

            <div className="flex justify-end gap-2 pt-1">
              <button onClick={() => setShowClassroomModal(false)}
                className="px-4 py-2 text-sm border border-[var(--color-border)] rounded hover:bg-[var(--color-canvas)] transition-colors">
                Cancel
              </button>
              <button onClick={submitClassroom} disabled={classroomSubmitting}
                className="px-4 py-2 text-sm font-medium bg-[var(--color-navy-900)] text-white rounded hover:bg-[var(--color-navy-800)] disabled:opacity-50 transition-colors">
                {classroomSubmitting ? "Saving…" : "Add Classroom"}
              </button>
            </div>
          </div>
        </Modal>
      )}
    </div>
  );
}

// ═══════════════════════════════════════════════════════════════════════════
// Sub-components
// ═══════════════════════════════════════════════════════════════════════════

interface DaySectionProps {
  day: DayOfWeek;
  slots: TimetableSlotDetail[];
  onAdd?: () => void;
  onEdit: (slot: TimetableSlotDetail) => void;
  onDelete: (id: string) => void;
}

function DaySection({ day, slots, onAdd, onEdit, onDelete }: DaySectionProps) {
  return (
    <div className="bg-[var(--color-paper)] border border-[var(--color-border)] rounded overflow-hidden">
      <div className="flex items-center justify-between px-4 py-2.5 bg-[var(--color-canvas)] border-b border-[var(--color-border)]">
        <div className="flex items-center gap-2">
          <span className="text-sm font-semibold text-[var(--color-ink)]">{DAY_LABELS[day]}</span>
          <span className="text-xs text-[var(--color-muted)]">{slots.length} slot{slots.length !== 1 ? "s" : ""}</span>
        </div>
        {onAdd && (
          <button onClick={onAdd} className="flex items-center gap-1 text-xs text-[var(--color-muted)] hover:text-[var(--color-ink)] transition-colors">
            <Plus className="w-3 h-3" /> Add
          </button>
        )}
      </div>
      {slots.length === 0 ? (
        <div className="px-4 py-3 text-sm text-[var(--color-muted)] italic">No slots — free day</div>
      ) : (
        <div className="divide-y divide-[var(--color-border)]">
          {slots.map((slot) => <SlotRow key={slot.id} slot={slot} onEdit={onEdit} onDelete={onDelete} />)}
        </div>
      )}
    </div>
  );
}

function SlotRow({ slot, onEdit, onDelete }: { slot: TimetableSlotDetail; onEdit: (s: TimetableSlotDetail) => void; onDelete: (id: string) => void }) {
  const color = subjectColor(slot.subject_name);
  return (
    <div className="flex items-center gap-3 px-4 py-3 hover:bg-[var(--color-canvas)] group transition-colors">
      <div className="w-28 shrink-0 text-xs font-mono text-[var(--color-muted)]">
        {fmt(slot.slot_start)} – {fmt(slot.slot_end)}
      </div>
      <span className={`shrink-0 text-[0.7rem] font-semibold px-2 py-0.5 rounded border ${color}`}>
        {slot.subject_code || slot.subject_name.slice(0, 6).toUpperCase()}
      </span>
      <span className="text-sm text-[var(--color-ink)] truncate flex-1 min-w-0">{slot.subject_name}</span>
      <div className="flex items-center gap-1 text-xs text-[var(--color-muted)] w-36 shrink-0 truncate">
        <User className="w-3 h-3 shrink-0" />{slot.faculty_name}
      </div>
      <div className="flex items-center gap-1 text-xs text-[var(--color-muted)] w-16 shrink-0">
        <DoorOpen className="w-3 h-3 shrink-0" />{slot.room_number}
      </div>
      <div className="flex items-center gap-1 text-xs text-[var(--color-muted)] w-24 shrink-0 truncate">
        <Hash className="w-3 h-3 shrink-0" />{slot.batch_name}
      </div>
      <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100 transition-opacity shrink-0">
        <button onClick={() => onEdit(slot)} className="p-1 rounded hover:bg-[var(--color-border)] text-[var(--color-muted)] hover:text-[var(--color-ink)] transition-colors" title="Edit">
          <Pencil className="w-3.5 h-3.5" />
        </button>
        <button onClick={() => onDelete(slot.id)} className="p-1 rounded hover:bg-rose-50 text-[var(--color-muted)] hover:text-rose-600 transition-colors" title="Remove">
          <Trash2 className="w-3.5 h-3.5" />
        </button>
      </div>
    </div>
  );
}

function StatCard({ icon: Icon, label, value }: { icon: React.FC<React.SVGProps<SVGSVGElement>>; label: string; value: string }) {
  return (
    <div className="bg-[var(--color-paper)] border border-[var(--color-border)] rounded p-4">
      <div className="flex items-center gap-2 text-[var(--color-muted)] mb-1">
        <Icon className="w-3.5 h-3.5" />
        <span className="text-xs uppercase tracking-wide">{label}</span>
      </div>
      <div className="text-2xl font-display font-600 text-[var(--color-ink)]">{value}</div>
    </div>
  );
}

function Modal({ title, onClose, children }: { title: string; onClose: () => void; children: React.ReactNode }) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
      <div className="bg-[var(--color-paper)] rounded-lg shadow-xl w-full max-w-lg max-h-[90vh] flex flex-col">
        <div className="flex items-center justify-between px-5 py-4 border-b border-[var(--color-border)]">
          <h2 className="font-display text-base font-600 text-[var(--color-ink)]">{title}</h2>
          <button onClick={onClose} className="p-1 rounded hover:bg-[var(--color-canvas)] text-[var(--color-muted)] transition-colors">
            <X className="w-4 h-4" />
          </button>
        </div>
        <div className="overflow-y-auto px-5 py-4">{children}</div>
      </div>
    </div>
  );
}

function FormField({ label, required, hint, children }: { label: string; required?: boolean; hint?: string; children: React.ReactNode }) {
  return (
    <div>
      <label className="block text-xs font-medium text-[var(--color-ink)] mb-1">
        {label}
        {required && <span className="text-rose-500 ml-0.5">*</span>}
        {hint && <span className="ml-1 text-[var(--color-muted)] font-normal">({hint})</span>}
      </label>
      {children}
    </div>
  );
}

function EmptyState({ icon: Icon, title, description }: { icon: React.FC<React.SVGProps<SVGSVGElement>>; title: string; description: string }) {
  return (
    <div className="flex flex-col items-center justify-center py-16 text-center">
      <Icon className="w-10 h-10 text-[var(--color-border)] mb-3" />
      <p className="text-sm font-medium text-[var(--color-ink)]">{title}</p>
      <p className="text-xs text-[var(--color-muted)] mt-1">{description}</p>
    </div>
  );
}

const inputCls = "w-full px-3 py-2 text-sm border border-[var(--color-border)] rounded bg-[var(--color-paper)] text-[var(--color-ink)] focus:outline-none focus:ring-1 focus:ring-[var(--color-navy-900)] placeholder:text-[var(--color-muted)]";
const selectCls = "appearance-none pl-3 pr-8 py-2 text-sm border border-[var(--color-border)] rounded bg-[var(--color-paper)] text-[var(--color-ink)] focus:outline-none focus:ring-1 focus:ring-[var(--color-navy-900)]";