"use client";

/**
 * components/students/student-form.tsx
 * ──────────────────────────────────────
 * Hardcoded to 4 departments (CSE, ECE, Mech, Civil) all offering B.Tech only.
 * No API calls needed for academic placement — fully self-contained.
 * last_name is optional.
 * roll_number field added (optional).
 */

import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Loader2, Save, X } from "lucide-react";
import {
  studentFormSchema,
  type StudentFormInput,
  type StudentFormValues,
} from "@/lib/validation/student-schema";
import { Field } from "@/components/ui/field";
import { cn } from "@/lib/utils/cn";
import { ApiError } from "@/lib/api/client";
import type { Student } from "@/types/student";

interface StudentFormProps {
  mode: "create" | "edit";
  initialValues?: Partial<StudentFormInput>;
  onSubmit: (values: StudentFormValues) => Promise<Student>;
  submitLabel?: string;
}

const inputClass = (hasError: boolean) =>
  cn("input-field", hasError && "has-error");

const DEPARTMENTS = [
  "Computer Science & Engineering (CSE)",
  "Electronics & Communication Engineering (ECE)",
  "Mechanical Engineering (Mech)",
  "Civil Engineering (Civil)",
];

// All departments offer only B.Tech
const COURSE = "B.Tech";

// Semester options
const SEMESTERS = ["1st", "2nd", "3rd", "4th", "5th", "6th", "7th", "8th"];

export function StudentForm({
  mode,
  initialValues,
  onSubmit,
  submitLabel,
}: StudentFormProps) {
  const router = useRouter();
  const [serverError, setServerError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<StudentFormInput, unknown, StudentFormValues>({
    resolver: zodResolver(studentFormSchema),
    defaultValues: {
      category: "general",
      blood_group: "unknown",
      admission_year: new Date().getFullYear(),
      course_name: COURSE,
      ...initialValues,
    },
  });

  async function handleFormSubmit(values: StudentFormValues) {
    setServerError(null);
    try {
      const student = await onSubmit(values);
      router.push(`/students/${student.id}`);
    } catch (err) {
      if (err instanceof ApiError) {
        const fieldErrors = err.fieldErrors;
        if (Object.keys(fieldErrors).length > 0) {
          for (const [field, message] of Object.entries(fieldErrors)) {
            setError(field as keyof StudentFormValues, { message });
          }
        } else {
          setServerError(err.message);
        }
      } else {
        setServerError("Something went wrong. Please try again.");
      }
    }
  }

  return (
    <form onSubmit={handleSubmit(handleFormSubmit)} className="space-y-8">
      {serverError && (
        <div className="rounded-[var(--radius-card)] border border-[var(--color-brick)] bg-[var(--color-brick-dim)] px-4 py-3 text-sm text-[var(--color-brick-700)]">
          {serverError}
        </div>
      )}

      {/* ── Personal details ──────────────────────────────────────────── */}
      <section className="card p-6">
        <h2 className="font-display text-lg font-600 text-[var(--color-navy-900)] mb-1">
          Personal Details
        </h2>
        <p className="text-sm text-[var(--color-warmgray-500)] mb-5">
          As they appear on official identity documents.
        </p>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-5">
          <Field label="First name" htmlFor="first_name" required error={errors.first_name?.message}>
            <input
              id="first_name"
              className={inputClass(!!errors.first_name)}
              placeholder="Arjun"
              {...register("first_name")}
            />
          </Field>

          <Field label="Last name" htmlFor="last_name" error={errors.last_name?.message} hint="Optional">
            <input
              id="last_name"
              className={inputClass(!!errors.last_name)}
              placeholder="Mehta"
              {...register("last_name")}
            />
          </Field>

          <Field label="Father's name" htmlFor="father_name" required error={errors.father_name?.message}>
            <input
              id="father_name"
              className={inputClass(!!errors.father_name)}
              placeholder="Rajesh Mehta"
              {...register("father_name")}
            />
          </Field>

          <Field label="Mother's name" htmlFor="mother_name" required error={errors.mother_name?.message}>
            <input
              id="mother_name"
              className={inputClass(!!errors.mother_name)}
              placeholder="Sunita Mehta"
              {...register("mother_name")}
            />
          </Field>

          <Field label="Date of birth" htmlFor="date_of_birth" required error={errors.date_of_birth?.message} hint="Must be at least 14 years old">
            <input
              id="date_of_birth"
              type="date"
              className={inputClass(!!errors.date_of_birth)}
              {...register("date_of_birth")}
            />
          </Field>

          <Field label="Gender" htmlFor="gender" required error={errors.gender?.message}>
            <select id="gender" className={inputClass(!!errors.gender)} {...register("gender")}>
              <option value="">Select gender</option>
              <option value="male">Male</option>
              <option value="female">Female</option>
              <option value="other">Other</option>
            </select>
          </Field>

          <Field label="Category" htmlFor="category">
            <select id="category" className="input-field" {...register("category")}>
              <option value="general">General</option>
              <option value="obc">OBC</option>
              <option value="sc">SC</option>
              <option value="st">ST</option>
              <option value="ews">EWS</option>
              <option value="other">Other</option>
            </select>
          </Field>

          <Field label="Blood group" htmlFor="blood_group">
            <select id="blood_group" className="input-field" {...register("blood_group")}>
              {["unknown", "A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"].map((bg) => (
                <option key={bg} value={bg}>{bg === "unknown" ? "Unknown" : bg}</option>
              ))}
            </select>
          </Field>
        </div>
      </section>

      {/* ── Contact ───────────────────────────────────────────────────── */}
      <section className="card p-6">
        <h2 className="font-display text-lg font-600 text-[var(--color-navy-900)] mb-1">
          Contact Information
        </h2>
        <p className="text-sm text-[var(--color-warmgray-500)] mb-5">
          Email must be unique across all students.
        </p>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-5">
          <Field label="Email" htmlFor="email" required error={errors.email?.message}>
            <input
              id="email"
              type="email"
              className={inputClass(!!errors.email)}
              placeholder="arjun.mehta@student.edu"
              {...register("email")}
            />
          </Field>

          <Field label="Mobile number" htmlFor="phone" required error={errors.phone?.message}>
            <input
              id="phone"
              className={inputClass(!!errors.phone)}
              placeholder="9876500001"
              maxLength={10}
              {...register("phone")}
            />
          </Field>

          <Field label="Alternate mobile" htmlFor="alt_mobile" error={errors.alt_mobile?.message} hint="Optional">
            <input
              id="alt_mobile"
              className={inputClass(!!errors.alt_mobile)}
              placeholder="9876500002"
              maxLength={10}
              {...register("alt_mobile")}
            />
          </Field>
        </div>
      </section>

      {/* ── Address ───────────────────────────────────────────────────── */}
      <section className="card p-6">
        <h2 className="font-display text-lg font-600 text-[var(--color-navy-900)] mb-1">
          Permanent Address
        </h2>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-5 mt-5">
          <Field label="Address" htmlFor="address" required error={errors.address?.message} className="sm:col-span-2">
            <input
              id="address"
              className={inputClass(!!errors.address)}
              placeholder="12 Rose Garden, Sector 22"
              {...register("address")}
            />
          </Field>

          <Field label="State" htmlFor="state" required error={errors.state?.message}>
            <input
              id="state"
              className={inputClass(!!errors.state)}
              placeholder="Punjab"
              {...register("state")}
            />
          </Field>

          <Field label="District" htmlFor="district" required error={errors.district?.message}>
            <input
              id="district"
              className={inputClass(!!errors.district)}
              placeholder="Ludhiana"
              {...register("district")}
            />
          </Field>

          <Field label="PIN code" htmlFor="pincode" required error={errors.pincode?.message}>
            <input
              id="pincode"
              className={inputClass(!!errors.pincode)}
              placeholder="141001"
              maxLength={6}
              {...register("pincode")}
            />
          </Field>
        </div>
      </section>

      {/* ── Academic Placement ────────────────────────────────────────── */}
      <section className="card p-6">
        <h2 className="font-display text-lg font-600 text-[var(--color-navy-900)] mb-1">
          Academic Placement
        </h2>
        <p className="text-sm text-[var(--color-warmgray-500)] mb-5">
          Select the student's department and semester.
        </p>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-5">

          {/* Department dropdown — hardcoded 4 departments */}
          <Field label="Department" htmlFor="department_name" required error={errors.department_name?.message}>
            <select
              id="department_name"
              className={inputClass(!!errors.department_name)}
              {...register("department_name")}
            >
              <option value="">Select department</option>
              {DEPARTMENTS.map((d) => (
                <option key={d} value={d}>{d}</option>
              ))}
            </select>
          </Field>

          {/* Course — always B.Tech, shown as read-only */}
          <Field label="Course" htmlFor="course_name">
            <input
              id="course_name"
              className="input-field bg-[var(--color-canvas)] cursor-not-allowed"
              value={COURSE}
              readOnly
              {...register("course_name")}
            />
          </Field>

          {/* Semester */}
          <Field label="Current Semester" htmlFor="batch_name" required error={errors.batch_name?.message}>
            <select
              id="batch_name"
              className={inputClass(!!errors.batch_name)}
              {...register("batch_name")}
            >
              <option value="">Select semester</option>
              {SEMESTERS.map((s) => (
                <option key={s} value={`Semester ${s}`}>{s} Semester</option>
              ))}
            </select>
          </Field>

          {/* Roll number — optional */}
          <Field label="Roll number" htmlFor="roll_number" error={errors.roll_number?.message} hint="Optional">
            <input
              id="roll_number"
              className={inputClass(!!errors.roll_number)}
              placeholder="e.g. 2024CSE001"
              {...register("roll_number")}
            />
          </Field>

          <Field label="Admission year" htmlFor="admission_year" required error={errors.admission_year?.message}>
            <input
              id="admission_year"
              type="number"
              className={inputClass(!!errors.admission_year)}
              {...register("admission_year")}
            />
          </Field>

          <Field label="University reg. number" htmlFor="reg_number" error={errors.reg_number?.message} hint="Optional — assigned later">
            <input
              id="reg_number"
              className="input-field"
              placeholder="UNIV/CSE/2024/001"
              {...register("reg_number")}
            />
          </Field>
        </div>
      </section>

      {/* ── Actions ───────────────────────────────────────────────────── */}
      <div className="flex items-center justify-end gap-3 pb-4">
        <button
          type="button"
          onClick={() => router.back()}
          className="btn btn-secondary"
          disabled={isSubmitting}
        >
          <X className="w-4 h-4" />
          Cancel
        </button>
        <button type="submit" className="btn btn-primary" disabled={isSubmitting}>
          {isSubmitting ? (
            <Loader2 className="w-4 h-4 animate-spin" />
          ) : (
            <Save className="w-4 h-4" />
          )}
          {submitLabel ?? (mode === "create" ? "Register Student" : "Save Changes")}
        </button>
      </div>
    </form>
  );
}