/**
 * components/fees/fee-structure-form.tsx
 * ─────────────────────────────────────────
 * Changes from original:
 *  - course_id UUID input → hardcoded "B.Tech" (read-only, matches student module)
 *  - semester_id UUID input → dropdown (1st–8th Semester)
 *  - academic_year → department dropdown added so structure is per-department
 */

import { useState } from "react";
import { Plus, Loader2 } from "lucide-react";
import { Field } from "@/components/ui/field";
import { useFeeCategories, useCreateFeeStructure } from "@/lib/hooks/use-fees";
import { ApiError } from "@/lib/api/client";

// Must match the semester UUIDs seeded in your DB — update these to real values
// if your backend requires real semester_id UUIDs. If it accepts plain text,
// these strings will be stored as-is.
const SEMESTERS = [
  { label: "1st Semester", value: "sem-1" },
  { label: "2nd Semester", value: "sem-2" },
  { label: "3rd Semester", value: "sem-3" },
  { label: "4th Semester", value: "sem-4" },
  { label: "5th Semester", value: "sem-5" },
  { label: "6th Semester", value: "sem-6" },
  { label: "7th Semester", value: "sem-7" },
  { label: "8th Semester", value: "sem-8" },
];

const DEPARTMENTS = [
  { label: "Computer Science & Engineering (CSE)", value: "cse" },
  { label: "Electronics & Communication Engineering (ECE)", value: "ece" },
  { label: "Mechanical Engineering (Mech)", value: "mech" },
  { label: "Civil Engineering (Civil)", value: "civil" },
];

// B.Tech is the only course — used as course_id surrogate
const COURSE_VALUE = "btech";

export function FeeStructureForm({ onCreated }: { onCreated?: () => void }) {
  const { data: categories } = useFeeCategories();
  const createStructure = useCreateFeeStructure();

  const [feeCatId, setFeeCatId]     = useState("");
  const [department, setDepartment] = useState("");
  const [semester, setSemester]     = useState("");
  const [academicYear, setAcademicYear] = useState(new Date().getFullYear());
  const [amount, setAmount]         = useState("");
  const [finePerDay, setFinePerDay] = useState("0");
  const [dueDate, setDueDate]       = useState("");
  const [error, setError]           = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);

    if (!semester) { setError("Please select a semester"); return; }
    if (!department) { setError("Please select a department"); return; }

    try {
      await createStructure.mutateAsync({
        payload: {
          fee_cat_id:   feeCatId,
          course_id:    `${COURSE_VALUE}-${department}`,   // e.g. "btech-cse"
          semester_id:  semester,                           // e.g. "sem-3"
          academic_year: academicYear,
          amount:       parseFloat(amount),
          fine_per_day: parseFloat(finePerDay || "0"),
          due_date:     dueDate,
        },
        createdBy: "admin",
      });
      // Reset form
      setFeeCatId("");
      setDepartment("");
      setSemester("");
      setAmount("");
      setFinePerDay("0");
      setDueDate("");
      onCreated?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create fee structure");
    }
  }

  return (
    <form onSubmit={handleSubmit} className="card p-6">
      <h3 className="font-display text-base font-600 text-[var(--color-navy-900)] mb-1">
        Configure Fee Structure
      </h3>
      <p className="text-sm text-[var(--color-warmgray-500)] mb-5">
        Sets the fee amount per category, department, and semester.
      </p>

      {error && (
        <div className="mb-4 rounded-[var(--radius-card)] border border-[var(--color-brick)] bg-[var(--color-brick-dim)] px-3 py-2 text-sm text-[var(--color-brick-700)]">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-5">

        {/* Fee category */}
        <Field label="Fee category" htmlFor="fee_cat_id" required>
          <select
            id="fee_cat_id"
            className="input-field"
            value={feeCatId}
            onChange={(e) => setFeeCatId(e.target.value)}
            required
          >
            <option value="">Select category</option>
            {categories?.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name} ({c.code})
              </option>
            ))}
          </select>
        </Field>

        {/* Academic year */}
        <Field label="Academic year" htmlFor="academic_year" required>
          <input
            id="academic_year"
            type="number"
            className="input-field"
            value={academicYear}
            onChange={(e) => setAcademicYear(Number(e.target.value))}
            required
            min={2000}
          />
        </Field>

        {/* Department — replaces course_id UUID */}
        <Field label="Department" htmlFor="department" required>
          <select
            id="department"
            className="input-field"
            value={department}
            onChange={(e) => setDepartment(e.target.value)}
            required
          >
            <option value="">Select department</option>
            {DEPARTMENTS.map((d) => (
              <option key={d.value} value={d.value}>{d.label}</option>
            ))}
          </select>
        </Field>

        {/* Course — always B.Tech, read-only */}
        <Field label="Course" htmlFor="course">
          <input
            id="course"
            className="input-field bg-[var(--color-canvas)] cursor-not-allowed"
            value="B.Tech"
            readOnly
          />
        </Field>

        {/* Semester — replaces semester_id UUID */}
        <Field label="Semester" htmlFor="semester" required>
          <select
            id="semester"
            className="input-field"
            value={semester}
            onChange={(e) => setSemester(e.target.value)}
            required
          >
            <option value="">Select semester</option>
            {SEMESTERS.map((s) => (
              <option key={s.value} value={s.value}>{s.label}</option>
            ))}
          </select>
        </Field>

        {/* Amount */}
        <Field label="Amount (₹)" htmlFor="amount" required>
          <input
            id="amount"
            type="number"
            step="0.01"
            className="input-field"
            placeholder="45000.00"
            value={amount}
            onChange={(e) => setAmount(e.target.value)}
            required
            min={0.01}
          />
        </Field>

        {/* Fine per day */}
        <Field label="Fine per day (₹)" htmlFor="fine_per_day" hint="Applied after due date">
          <input
            id="fine_per_day"
            type="number"
            step="0.01"
            className="input-field"
            value={finePerDay}
            onChange={(e) => setFinePerDay(e.target.value)}
            min={0}
          />
        </Field>

        {/* Due date */}
        <Field label="Due date" htmlFor="due_date" required>
          <input
            id="due_date"
            type="date"
            className="input-field"
            value={dueDate}
            onChange={(e) => setDueDate(e.target.value)}
            required
          />
        </Field>

      </div>

      <div className="flex justify-end mt-5">
        <button
          type="submit"
          className="btn btn-primary"
          disabled={createStructure.isPending}
        >
          {createStructure.isPending ? (
            <Loader2 className="w-4 h-4 animate-spin" />
          ) : (
            <Plus className="w-4 h-4" />
          )}
          Create Fee Structure
        </button>
      </div>
    </form>
  );
}
