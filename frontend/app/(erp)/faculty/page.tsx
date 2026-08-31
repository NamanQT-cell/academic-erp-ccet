"use client";

/**
 * app/(erp)/faculty/page.tsx
 * ───────────────────────────
 * Faculty & Course Management module.
 *
 * Views (tab-based):
 *  1. Faculty      — list, add, edit, deactivate faculty members
 *  2. Subjects     — course curriculum catalogue, add/edit subjects
 *  3. Assignments  — assign faculty to subjects per semester/batch
 *  4. Workload     — weekly hours tracker, overload warnings
 */

import { useState } from "react";
import {
  UserCog, BookOpen, Link2, BarChart2,
  Plus, Pencil, Trash2, X, Loader2,
  AlertTriangle, CheckCircle2, RefreshCw,
  ChevronDown, User, Clock, GraduationCap,
} from "lucide-react";
import { Topbar } from "@/components/layout/topbar";
import { PageLoading } from "@/components/ui/spinner";
import { ApiError } from "@/lib/api/client";
import { useQueryClient } from "@tanstack/react-query";
import {
  useFacultyList,
  useCreateFaculty,
  useUpdateFaculty,
  useDeactivateFaculty,
  useSubjectList,
  useCreateSubject,
  useDeactivateSubject,
  useAssignmentList,
  useCreateAssignment,
  useRemoveAssignment,
  useWorkloadReport,
} from "@/lib/hooks/use-faculty";
import type {
  Faculty,
  Subject,
  FacultyDesignation,
  SubjectType,
} from "@/types/faculty";
import {
  DESIGNATION_LABELS,
  SUBJECT_TYPE_LABELS,
  SUBJECT_TYPE_COLORS,
  DEPARTMENTS,
  SEMESTER_OPTIONS,
} from "@/types/faculty";

// ── helpers ────────────────────────────────────────────────────────────────

type TabId = "faculty" | "subjects" | "assignments" | "workload";

const inputCls = "input-field";
const selectCls = "input-field";

function ErrorBanner({ message }: { message: string }) {
  return (
    <div className="flex items-center gap-2 text-sm text-[var(--color-brick-700)] bg-[var(--color-brick-dim)] border border-[var(--color-brick)] rounded px-4 py-2.5 mb-4">
      <AlertTriangle className="w-4 h-4 shrink-0" />
      {message}
    </div>
  );
}

function Modal({ title, onClose, children }: { title: string; onClose: () => void; children: React.ReactNode }) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
      <div className="bg-[var(--color-paper)] rounded-lg shadow-xl w-full max-w-lg max-h-[90vh] flex flex-col">
        <div className="flex items-center justify-between px-5 py-4 border-b border-[var(--color-border)]">
          <h2 className="font-display text-base font-600 text-[var(--color-ink)]">{title}</h2>
          <button onClick={onClose} className="p-1 rounded hover:bg-[var(--color-canvas)] text-[var(--color-muted)]">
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
        {hint && <span className="ml-1 font-normal text-[var(--color-muted)]">({hint})</span>}
      </label>
      {children}
    </div>
  );
}

// ═══════════════════════════════════════════════════════════════════════════
// Page
// ═══════════════════════════════════════════════════════════════════════════

export default function FacultyPage() {
  const [tab, setTab] = useState<TabId>("faculty");

  return (
    <>
      <Topbar
        title="Faculty & Courses"
        description="Manage faculty profiles, subject catalogue, course assignments, and workload"
      />

      {/* Tab bar */}
      <div className="border-b border-[var(--color-border)] bg-[var(--color-paper)] px-8">
        <div className="flex gap-0">
          {([
            { id: "faculty" as TabId,     label: "Faculty",     icon: UserCog    },
            { id: "subjects" as TabId,    label: "Subjects",    icon: BookOpen   },
            { id: "assignments" as TabId, label: "Assignments", icon: Link2      },
            { id: "workload" as TabId,    label: "Workload",    icon: BarChart2  },
          ]).map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              onClick={() => setTab(id)}
              className={`flex items-center gap-1.5 px-4 py-3 text-sm font-medium border-b-2 transition-colors ${
                tab === id
                  ? "border-[var(--color-navy-900)] text-[var(--color-navy-900)]"
                  : "border-transparent text-[var(--color-muted)] hover:text-[var(--color-ink)]"
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              {label}
            </button>
          ))}
        </div>
      </div>

      <div className="px-8 py-6 max-w-5xl">
        {tab === "faculty"     && <FacultyTab />}
        {tab === "subjects"    && <SubjectsTab />}
        {tab === "assignments" && <AssignmentsTab />}
        {tab === "workload"    && <WorkloadTab />}
      </div>
    </>
  );
}

// ═══════════════════════════════════════════════════════════════════════════
// TAB 1 — Faculty
// ═══════════════════════════════════════════════════════════════════════════

interface FacultyForm {
  dept_name: string;
  faculty_code: string;
  full_name: string;
  designation: FacultyDesignation;
  specialisation: string;
  email: string;
  mobile: string;
  joining_date: string;
  max_weekly_hours: string;
}

const EMPTY_FAC_FORM: FacultyForm = {
  dept_name: "",
  faculty_code: "",
  full_name: "",
  designation: "assistant_professor",
  specialisation: "",
  email: "",
  mobile: "",
  joining_date: "",
  max_weekly_hours: "18",
};

function FacultyTab() {
  const { data: facultyList, isLoading, refetch } = useFacultyList();
  const createFaculty = useCreateFaculty();
  const deactivate    = useDeactivateFaculty();

  const [showModal, setShowModal]   = useState(false);
  const [editing, setEditing]       = useState<Faculty | null>(null);
  const [form, setForm]             = useState<FacultyForm>(EMPTY_FAC_FORM);
  const [error, setError]           = useState("");
  const [deptFilter, setDeptFilter] = useState("");

  // Get dept_id from dept_name — for now we pass dept_name as surrogate
  // (your backend stores dept_id; if depts are seeded, pick from dropdown)
  const updateFaculty = useUpdateFaculty(editing?.id ?? "");

  function openAdd() {
    setEditing(null);
    setForm(EMPTY_FAC_FORM);
    setError("");
    setShowModal(true);
  }

  function openEdit(f: Faculty) {
    setEditing(f);
    setForm({
      dept_name: "",
      faculty_code: f.faculty_code,
      full_name: f.full_name,
      designation: f.designation,
      specialisation: f.specialisation ?? "",
      email: f.email,
      mobile: f.mobile ?? "",
      joining_date: f.joining_date ?? "",
      max_weekly_hours: String(f.max_weekly_hours),
    });
    setError("");
    setShowModal(true);
  }

  async function handleSubmit() {
    if (!form.full_name.trim()) { setError("Full name is required"); return; }
    if (!form.email.trim())     { setError("Email is required"); return; }
    if (!form.faculty_code.trim()) { setError("Faculty code is required"); return; }

    setError("");
    try {
      if (editing) {
        await updateFaculty.mutateAsync({
          full_name:        form.full_name,
          designation:      form.designation,
          specialisation:   form.specialisation || undefined,
          email:            form.email,
          mobile:           form.mobile || undefined,
          joining_date:     form.joining_date || undefined,
          max_weekly_hours: parseInt(form.max_weekly_hours),
        });
      } else {
        // dept_id: ideally fetched from /departments; using placeholder UUID
        // that matches your seeded department — update per your DB seed
        await createFaculty.mutateAsync({
          dept_id:          "a1000000-0000-0000-0000-000000000001",
          faculty_code:     form.faculty_code,
          full_name:        form.full_name,
          designation:      form.designation,
          specialisation:   form.specialisation || undefined,
          email:            form.email,
          mobile:           form.mobile || undefined,
          joining_date:     form.joining_date || undefined,
          max_weekly_hours: parseInt(form.max_weekly_hours),
        });
      }
      setShowModal(false);
      refetch();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Failed to save faculty");
    }
  }

  async function handleDeactivate(id: string, name: string) {
    if (!confirm(`Deactivate ${name}?`)) return;
    await deactivate.mutateAsync(id);
  }

  const filtered = deptFilter
    ? facultyList?.filter((f) => f.dept_id === deptFilter)
    : facultyList;

  return (
    <div>
      <div className="flex items-center justify-between mb-5">
        <h2 className="font-display text-lg font-600 text-[var(--color-navy-900)]">
          Faculty Members <span className="text-sm font-normal text-[var(--color-muted)] ml-1">({facultyList?.length ?? 0})</span>
        </h2>
        <button onClick={openAdd} className="btn btn-primary">
          <Plus className="w-4 h-4" /> Add Faculty
        </button>
      </div>

      {isLoading && <PageLoading />}

      {!isLoading && (
        <div className="space-y-2">
          {filtered?.length === 0 && (
            <div className="card p-8 text-center text-sm text-[var(--color-muted)]">
              No faculty members yet — add one to get started.
            </div>
          )}
          {filtered?.map((f) => (
            <div key={f.id} className="card p-4 flex items-center gap-4">
              {/* Avatar */}
              <div className="w-10 h-10 rounded-full bg-[var(--color-navy-100)] text-[var(--color-navy-800)] text-sm font-semibold flex items-center justify-center shrink-0">
                {f.full_name.split(" ").map((n) => n[0]).slice(0, 2).join("")}
              </div>

              <div className="flex-1 min-w-0">
                <div className="font-medium text-sm text-[var(--color-ink)]">{f.full_name}</div>
                <div className="flex items-center gap-3 mt-0.5 flex-wrap">
                  <span className="text-xs text-[var(--color-muted)]">{DESIGNATION_LABELS[f.designation]}</span>
                  <span className="text-xs font-mono text-[var(--color-muted)]">{f.faculty_code}</span>
                  <span className="text-xs text-[var(--color-muted)]">{f.email}</span>
                  {f.mobile && <span className="text-xs text-[var(--color-muted)]">{f.mobile}</span>}
                </div>
              </div>

              <div className="flex items-center gap-1 shrink-0">
                <span className="text-xs bg-[var(--color-canvas)] border border-[var(--color-border)] rounded px-2 py-0.5 text-[var(--color-muted)]">
                  Max {f.max_weekly_hours}h/wk
                </span>
                <button onClick={() => openEdit(f)} className="p-1.5 rounded hover:bg-[var(--color-canvas)] text-[var(--color-muted)] hover:text-[var(--color-ink)]">
                  <Pencil className="w-3.5 h-3.5" />
                </button>
                <button onClick={() => handleDeactivate(f.id, f.full_name)} className="p-1.5 rounded hover:bg-rose-50 text-[var(--color-muted)] hover:text-rose-600">
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {showModal && (
        <Modal title={editing ? "Edit Faculty" : "Add Faculty"} onClose={() => setShowModal(false)}>
          <div className="space-y-4">
            {error && <ErrorBanner message={error} />}

            <div className="grid grid-cols-2 gap-3">
              <FormField label="Full Name" required>
                <input className={inputCls} value={form.full_name}
                  onChange={(e) => setForm((f) => ({ ...f, full_name: e.target.value }))}
                  placeholder="Dr. Ramesh Kumar" />
              </FormField>
              <FormField label="Faculty Code" required hint="e.g. FAC-CSE-01">
                <input className={inputCls} value={form.faculty_code}
                  onChange={(e) => setForm((f) => ({ ...f, faculty_code: e.target.value }))}
                  placeholder="FAC-CSE-01" disabled={!!editing} />
              </FormField>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <FormField label="Department" required>
                <div className="relative">
                  <select className={selectCls} value={form.dept_name}
                    onChange={(e) => setForm((f) => ({ ...f, dept_name: e.target.value }))}>
                    <option value="">Select department</option>
                    {DEPARTMENTS.map((d) => (
                      <option key={d.code} value={d.code}>{d.name}</option>
                    ))}
                  </select>
                  <ChevronDown className="absolute right-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-[var(--color-muted)] pointer-events-none" />
                </div>
              </FormField>
              <FormField label="Designation">
                <div className="relative">
                  <select className={selectCls} value={form.designation}
                    onChange={(e) => setForm((f) => ({ ...f, designation: e.target.value as FacultyDesignation }))}>
                    {(Object.entries(DESIGNATION_LABELS) as [FacultyDesignation, string][]).map(([v, l]) => (
                      <option key={v} value={v}>{l}</option>
                    ))}
                  </select>
                  <ChevronDown className="absolute right-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-[var(--color-muted)] pointer-events-none" />
                </div>
              </FormField>
            </div>

            <FormField label="Specialisation" hint="Optional">
              <input className={inputCls} value={form.specialisation}
                onChange={(e) => setForm((f) => ({ ...f, specialisation: e.target.value }))}
                placeholder="e.g. Machine Learning, VLSI Design" />
            </FormField>

            <div className="grid grid-cols-2 gap-3">
              <FormField label="Email" required>
                <input type="email" className={inputCls} value={form.email}
                  onChange={(e) => setForm((f) => ({ ...f, email: e.target.value }))}
                  placeholder="ramesh@college.edu" />
              </FormField>
              <FormField label="Mobile" hint="Optional">
                <input className={inputCls} value={form.mobile}
                  onChange={(e) => setForm((f) => ({ ...f, mobile: e.target.value }))}
                  placeholder="9876500001" maxLength={10} />
              </FormField>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <FormField label="Joining Date" hint="Optional">
                <input type="date" className={inputCls} value={form.joining_date}
                  onChange={(e) => setForm((f) => ({ ...f, joining_date: e.target.value }))} />
              </FormField>
              <FormField label="Max Weekly Hours">
                <input type="number" className={inputCls} value={form.max_weekly_hours}
                  onChange={(e) => setForm((f) => ({ ...f, max_weekly_hours: e.target.value }))}
                  min={1} max={40} />
              </FormField>
            </div>

            <div className="flex justify-end gap-2 pt-1">
              <button onClick={() => setShowModal(false)} className="btn btn-secondary">Cancel</button>
              <button onClick={handleSubmit} disabled={createFaculty.isPending || updateFaculty.isPending} className="btn btn-primary">
                {(createFaculty.isPending || updateFaculty.isPending) && <Loader2 className="w-4 h-4 animate-spin" />}
                {editing ? "Save Changes" : "Add Faculty"}
              </button>
            </div>
          </div>
        </Modal>
      )}
    </div>
  );
}

// ═══════════════════════════════════════════════════════════════════════════
// TAB 2 — Subjects
// ═══════════════════════════════════════════════════════════════════════════

interface SubjectForm {
  subject_code: string;
  subject_name: string;
  semester_number: string;
  credits: string;
  subject_type: SubjectType;
  max_internal: string;
  max_external: string;
  pass_marks: string;
}

const EMPTY_SUB_FORM: SubjectForm = {
  subject_code: "",
  subject_name: "",
  semester_number: "1",
  credits: "3",
  subject_type: "theory",
  max_internal: "30",
  max_external: "70",
  pass_marks: "40",
};

function SubjectsTab() {
  const [semFilter, setSemFilter] = useState<number | undefined>(undefined);
  const { data: subjects, isLoading, refetch } = useSubjectList(
    semFilter ? { semester_number: semFilter } : undefined
  );
  const createSubject     = useCreateSubject();
  const deactivateSubject = useDeactivateSubject();
  const qc = useQueryClient();

  const [showModal, setShowModal] = useState(false);
  const [form, setForm]           = useState<SubjectForm>(EMPTY_SUB_FORM);
  const [error, setError]         = useState("");

  async function handleSubmit() {
    if (!form.subject_code.trim()) { setError("Subject code is required"); return; }
    if (!form.subject_name.trim()) { setError("Subject name is required"); return; }
    setError("");
    try {
      await createSubject.mutateAsync({
        course_id:       "b1000000-0000-0000-0000-000000000001",
        subject_code:    form.subject_code,
        subject_name:    form.subject_name,
        semester_number: parseInt(form.semester_number),
        credits:         parseInt(form.credits),
        subject_type:    form.subject_type,
        max_internal:    parseFloat(form.max_internal),
        max_external:    parseFloat(form.max_external),
        pass_marks:      parseFloat(form.pass_marks),
      });
      setShowModal(false);
      setForm(EMPTY_SUB_FORM);
      await qc.invalidateQueries({ queryKey: ["subjects"] });
      refetch();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Failed to create subject");
    }
  }

  async function handleDeactivate(id: string, name: string) {
    if (!confirm(`Deactivate subject "${name}"?`)) return;
    await deactivateSubject.mutateAsync(id);
  }

  return (
    <div>
      <div className="flex items-center justify-between mb-5">
        <div className="flex items-center gap-3">
          <h2 className="font-display text-lg font-600 text-[var(--color-navy-900)]">Subject Catalogue</h2>
          <div className="relative">
            <select className="appearance-none pl-3 pr-7 py-1.5 text-xs border border-[var(--color-border)] rounded bg-[var(--color-paper)] text-[var(--color-ink)] focus:outline-none"
              value={semFilter ?? ""}
              onChange={(e) => setSemFilter(e.target.value ? parseInt(e.target.value) : undefined)}>
              <option value="">All Semesters</option>
              {SEMESTER_OPTIONS.map((s) => <option key={s} value={s}>Semester {s}</option>)}
            </select>
            <ChevronDown className="absolute right-2 top-1/2 -translate-y-1/2 w-3 h-3 text-[var(--color-muted)] pointer-events-none" />
          </div>
        </div>
        <button onClick={() => { setForm(EMPTY_SUB_FORM); setError(""); setShowModal(true); }} className="btn btn-primary">
          <Plus className="w-4 h-4" /> Add Subject
        </button>
      </div>

      {isLoading && <PageLoading />}

      {!isLoading && (
        <div className="card overflow-hidden">
          {subjects?.length === 0 ? (
            <div className="p-8 text-center text-sm text-[var(--color-muted)]">No subjects yet.</div>
          ) : (
            <table className="w-full text-sm">
              <thead className="bg-[var(--color-canvas)] border-b border-[var(--color-border)]">
                <tr>
                  {["Code", "Subject Name", "Sem", "Credits", "Type", "Internal", "External", ""].map((h) => (
                    <th key={h} className="px-4 py-2.5 text-left text-xs font-semibold text-[var(--color-muted)] uppercase tracking-wide">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--color-border)]">
                {subjects?.map((s) => (
                  <tr key={s.id} className="hover:bg-[var(--color-canvas)] transition-colors">
                    <td className="px-4 py-3 font-mono text-xs text-[var(--color-muted)]">{s.subject_code}</td>
                    <td className="px-4 py-3 font-medium text-[var(--color-ink)]">{s.subject_name}</td>
                    <td className="px-4 py-3 text-[var(--color-muted)]">{s.semester_number}</td>
                    <td className="px-4 py-3 text-[var(--color-muted)]">{s.credits}</td>
                    <td className="px-4 py-3">
                      <span className={`text-[0.7rem] font-medium px-2 py-0.5 rounded border ${SUBJECT_TYPE_COLORS[s.subject_type]}`}>
                        {SUBJECT_TYPE_LABELS[s.subject_type]}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-[var(--color-muted)]">{s.max_internal}</td>
                    <td className="px-4 py-3 text-[var(--color-muted)]">{s.max_external}</td>
                    <td className="px-4 py-3">
                      <button onClick={() => handleDeactivate(s.id, s.subject_name)}
                        className="p-1 rounded hover:bg-rose-50 text-[var(--color-muted)] hover:text-rose-600">
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {showModal && (
        <Modal title="Add Subject" onClose={() => setShowModal(false)}>
          <div className="space-y-4">
            {error && <ErrorBanner message={error} />}
            <div className="grid grid-cols-2 gap-3">
              <FormField label="Subject Code" required hint="e.g. CS301">
                <input className={inputCls} value={form.subject_code}
                  onChange={(e) => setForm((f) => ({ ...f, subject_code: e.target.value }))}
                  placeholder="CS301" />
              </FormField>
              <FormField label="Semester" required>
                <div className="relative">
                  <select className={selectCls} value={form.semester_number}
                    onChange={(e) => setForm((f) => ({ ...f, semester_number: e.target.value }))}>
                    {SEMESTER_OPTIONS.map((s) => <option key={s} value={s}>Semester {s}</option>)}
                  </select>
                  <ChevronDown className="absolute right-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-[var(--color-muted)] pointer-events-none" />
                </div>
              </FormField>
            </div>

            <FormField label="Subject Name" required>
              <input className={inputCls} value={form.subject_name}
                onChange={(e) => setForm((f) => ({ ...f, subject_name: e.target.value }))}
                placeholder="Data Structures and Algorithms" />
            </FormField>

            <div className="grid grid-cols-2 gap-3">
              <FormField label="Subject Type">
                <div className="relative">
                  <select className={selectCls} value={form.subject_type}
                    onChange={(e) => setForm((f) => ({ ...f, subject_type: e.target.value as SubjectType }))}>
                    {(Object.entries(SUBJECT_TYPE_LABELS) as [SubjectType, string][]).map(([v, l]) => (
                      <option key={v} value={v}>{l}</option>
                    ))}
                  </select>
                  <ChevronDown className="absolute right-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-[var(--color-muted)] pointer-events-none" />
                </div>
              </FormField>
              <FormField label="Credits">
                <input type="number" className={inputCls} value={form.credits}
                  onChange={(e) => setForm((f) => ({ ...f, credits: e.target.value }))}
                  min={1} max={6} />
              </FormField>
            </div>

            <div className="grid grid-cols-3 gap-3">
              <FormField label="Max Internal">
                <input type="number" className={inputCls} value={form.max_internal}
                  onChange={(e) => setForm((f) => ({ ...f, max_internal: e.target.value }))} />
              </FormField>
              <FormField label="Max External">
                <input type="number" className={inputCls} value={form.max_external}
                  onChange={(e) => setForm((f) => ({ ...f, max_external: e.target.value }))} />
              </FormField>
              <FormField label="Pass Marks">
                <input type="number" className={inputCls} value={form.pass_marks}
                  onChange={(e) => setForm((f) => ({ ...f, pass_marks: e.target.value }))} />
              </FormField>
            </div>

            <div className="flex justify-end gap-2 pt-1">
              <button onClick={() => setShowModal(false)} className="btn btn-secondary">Cancel</button>
              <button onClick={handleSubmit} disabled={createSubject.isPending} className="btn btn-primary">
                {createSubject.isPending && <Loader2 className="w-4 h-4 animate-spin" />}
                Add Subject
              </button>
            </div>
          </div>
        </Modal>
      )}
    </div>
  );
}

// ═══════════════════════════════════════════════════════════════════════════
// TAB 3 — Assignments
// ═══════════════════════════════════════════════════════════════════════════

function AssignmentsTab() {
  const { data: assignments, isLoading, refetch } = useAssignmentList();
  const { data: facultyList } = useFacultyList();
  const { data: subjects }    = useSubjectList();
  const createAssignment = useCreateAssignment();
  const removeAssignment = useRemoveAssignment();

  const [showModal, setShowModal] = useState(false);
  const [facultyId, setFacultyId] = useState("");
  const [subjectId, setSubjectId] = useState("");
  const [semesterLabel, setSemesterLabel] = useState("sem-1");
  const [batchLabel, setBatchLabel]       = useState("");
  const [error, setError] = useState("");

  async function handleSubmit() {
    if (!facultyId) { setError("Select a faculty member"); return; }
    if (!subjectId) { setError("Select a subject"); return; }
    setError("");
    try {
      await createAssignment.mutateAsync({
        faculty_id:  facultyId,
        subject_id:  subjectId,
        semester_id: `d1000000-0000-0000-0000-00000000000${semesterLabel.replace("sem-", "")}`,
        batch_id:    batchLabel || "c1000000-0000-0000-0000-000000000001",
      });
      setShowModal(false);
      refetch();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Failed to create assignment");
    }
  }

  async function handleRemove(id: string) {
    if (!confirm("Remove this assignment?")) return;
    await removeAssignment.mutateAsync(id);
  }

  return (
    <div>
      <div className="flex items-center justify-between mb-5">
        <h2 className="font-display text-lg font-600 text-[var(--color-navy-900)]">
          Course Assignments <span className="text-sm font-normal text-[var(--color-muted)] ml-1">({assignments?.length ?? 0})</span>
        </h2>
        <button onClick={() => { setError(""); setShowModal(true); }} className="btn btn-primary">
          <Plus className="w-4 h-4" /> Assign Faculty
        </button>
      </div>

      {isLoading && <PageLoading />}

      {!isLoading && (
        <div className="card overflow-hidden">
          {assignments?.length === 0 ? (
            <div className="p-8 text-center text-sm text-[var(--color-muted)]">
              No assignments yet — assign a faculty member to a subject.
            </div>
          ) : (
            <table className="w-full text-sm">
              <thead className="bg-[var(--color-canvas)] border-b border-[var(--color-border)]">
                <tr>
                  {["Faculty", "Subject", "Code", "Batch", "Assigned On", ""].map((h) => (
                    <th key={h} className="px-4 py-2.5 text-left text-xs font-semibold text-[var(--color-muted)] uppercase tracking-wide">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--color-border)]">
                {assignments?.map((a) => (
                  <tr key={a.id} className="hover:bg-[var(--color-canvas)] transition-colors">
                    <td className="px-4 py-3 font-medium text-[var(--color-ink)]">{a.faculty_name}</td>
                    <td className="px-4 py-3 text-[var(--color-ink)]">{a.subject_name}</td>
                    <td className="px-4 py-3 font-mono text-xs text-[var(--color-muted)]">{a.subject_code}</td>
                    <td className="px-4 py-3 text-[var(--color-muted)]">{a.batch_name}</td>
                    <td className="px-4 py-3 text-xs text-[var(--color-muted)]">
                      {new Date(a.assigned_at).toLocaleDateString("en-IN")}
                    </td>
                    <td className="px-4 py-3">
                      <button onClick={() => handleRemove(a.id)}
                        className="p-1 rounded hover:bg-rose-50 text-[var(--color-muted)] hover:text-rose-600">
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {showModal && (
        <Modal title="Assign Faculty to Subject" onClose={() => setShowModal(false)}>
          <div className="space-y-4">
            {error && <ErrorBanner message={error} />}

            <FormField label="Faculty Member" required>
              <div className="relative">
                <select className={selectCls} value={facultyId}
                  onChange={(e) => setFacultyId(e.target.value)}>
                  <option value="">Select faculty</option>
                  {facultyList?.map((f) => (
                    <option key={f.id} value={f.id}>{f.full_name} ({f.faculty_code})</option>
                  ))}
                </select>
                <ChevronDown className="absolute right-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-[var(--color-muted)] pointer-events-none" />
              </div>
            </FormField>

            <FormField label="Subject" required>
              <div className="relative">
                <select className={selectCls} value={subjectId}
                  onChange={(e) => setSubjectId(e.target.value)}>
                  <option value="">Select subject</option>
                  {subjects?.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.subject_code} — {s.subject_name} (Sem {s.semester_number})
                    </option>
                  ))}
                </select>
                <ChevronDown className="absolute right-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-[var(--color-muted)] pointer-events-none" />
              </div>
            </FormField>

            <div className="grid grid-cols-2 gap-3">
              <FormField label="Semester">
                <div className="relative">
                  <select className={selectCls} value={semesterLabel}
                    onChange={(e) => setSemesterLabel(e.target.value)}>
                    {SEMESTER_OPTIONS.map((s) => (
                      <option key={s} value={`sem-${s}`}>Semester {s}</option>
                    ))}
                  </select>
                  <ChevronDown className="absolute right-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-[var(--color-muted)] pointer-events-none" />
                </div>
              </FormField>
              <FormField label="Class / Batch" hint="e.g. CSE-A">
                <input className={inputCls} value={batchLabel}
                  onChange={(e) => setBatchLabel(e.target.value)}
                  placeholder="CSE-A 2024" />
              </FormField>
            </div>

            <div className="flex justify-end gap-2 pt-1">
              <button onClick={() => setShowModal(false)} className="btn btn-secondary">Cancel</button>
              <button onClick={handleSubmit} disabled={createAssignment.isPending} className="btn btn-primary">
                {createAssignment.isPending && <Loader2 className="w-4 h-4 animate-spin" />}
                Assign
              </button>
            </div>
          </div>
        </Modal>
      )}
    </div>
  );
}

// ═══════════════════════════════════════════════════════════════════════════
// TAB 4 — Workload
// ═══════════════════════════════════════════════════════════════════════════

function WorkloadTab() {
  const { data: report, isLoading, refetch } = useWorkloadReport();

  const overloaded = report?.filter((r) => r.is_overloaded) ?? [];
  const totalHours = report?.reduce((s, r) => s + r.total_hours_per_week, 0) ?? 0;

  return (
    <div>
      <div className="flex items-center justify-between mb-5">
        <h2 className="font-display text-lg font-600 text-[var(--color-navy-900)]">Weekly Workload Report</h2>
        <button onClick={() => refetch()} className="btn btn-secondary">
          <RefreshCw className="w-3.5 h-3.5" /> Refresh
        </button>
      </div>

      {/* Summary cards */}
      <div className="grid grid-cols-3 gap-4 mb-6">
        <div className="card p-4">
          <div className="flex items-center gap-2 text-[var(--color-muted)] mb-1">
            <User className="w-3.5 h-3.5" />
            <span className="text-xs uppercase tracking-wide">Faculty</span>
          </div>
          <div className="text-2xl font-display font-600 text-[var(--color-ink)]">{report?.length ?? 0}</div>
        </div>
        <div className="card p-4">
          <div className="flex items-center gap-2 text-[var(--color-muted)] mb-1">
            <Clock className="w-3.5 h-3.5" />
            <span className="text-xs uppercase tracking-wide">Total Hours/Week</span>
          </div>
          <div className="text-2xl font-display font-600 text-[var(--color-ink)]">{totalHours.toFixed(1)}</div>
        </div>
        <div className="card p-4">
          <div className="flex items-center gap-2 text-[var(--color-muted)] mb-1">
            <AlertTriangle className="w-3.5 h-3.5" />
            <span className="text-xs uppercase tracking-wide">Overloaded</span>
          </div>
          <div className={`text-2xl font-display font-600 ${overloaded.length > 0 ? "text-rose-600" : "text-[var(--color-ink)]"}`}>
            {overloaded.length}
          </div>
        </div>
      </div>

      {isLoading && <PageLoading />}

      {!isLoading && (
        <div className="card overflow-hidden">
          {report?.length === 0 ? (
            <div className="p-8 text-center text-sm text-[var(--color-muted)]">
              No faculty data yet.
            </div>
          ) : (
            <table className="w-full text-sm">
              <thead className="bg-[var(--color-canvas)] border-b border-[var(--color-border)]">
                <tr>
                  {["Faculty", "Department", "Slots", "Hours/Week", "Max Hours", "Remaining", "Status"].map((h) => (
                    <th key={h} className="px-4 py-2.5 text-left text-xs font-semibold text-[var(--color-muted)] uppercase tracking-wide">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--color-border)]">
                {report?.map((r) => {
                  const pct = Math.min(100, (r.total_hours_per_week / r.max_weekly_hours) * 100);
                  return (
                    <tr key={r.faculty_id} className={`hover:bg-[var(--color-canvas)] transition-colors ${r.is_overloaded ? "bg-rose-50/40" : ""}`}>
                      <td className="px-4 py-3">
                        <div className="font-medium text-[var(--color-ink)]">{r.full_name}</div>
                        <div className="text-xs text-[var(--color-muted)]">{r.faculty_code}</div>
                      </td>
                      <td className="px-4 py-3 text-[var(--color-muted)] text-xs">{r.dept_name}</td>
                      <td className="px-4 py-3 text-[var(--color-muted)]">{r.total_assigned_slots}</td>
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-2">
                          <span className="text-[var(--color-ink)] font-medium">{r.total_hours_per_week.toFixed(1)}</span>
                          <div className="w-16 h-1.5 rounded-full bg-[var(--color-border)] overflow-hidden">
                            <div
                              className={`h-full rounded-full ${r.is_overloaded ? "bg-rose-500" : pct > 80 ? "bg-amber-400" : "bg-emerald-500"}`}
                              style={{ width: `${pct}%` }}
                            />
                          </div>
                        </div>
                      </td>
                      <td className="px-4 py-3 text-[var(--color-muted)]">{r.max_weekly_hours}h</td>
                      <td className="px-4 py-3">
                        <span className={r.remaining_hours < 0 ? "text-rose-600 font-medium" : "text-emerald-600"}>
                          {r.remaining_hours < 0 ? `−${Math.abs(r.remaining_hours).toFixed(1)}h` : `+${r.remaining_hours.toFixed(1)}h`}
                        </span>
                      </td>
                      <td className="px-4 py-3">
                        {r.is_overloaded ? (
                          <span className="flex items-center gap-1 text-xs text-rose-600 font-medium">
                            <AlertTriangle className="w-3 h-3" /> Overloaded
                          </span>
                        ) : (
                          <span className="flex items-center gap-1 text-xs text-emerald-600">
                            <CheckCircle2 className="w-3 h-3" /> OK
                          </span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>
      )}
    </div>
  );
}