"use client";

import { use } from "react";
import Link from "next/link";
import {
  Pencil,
  FolderOpen,
  Mail,
  Phone,
  MapPin,
  Calendar,
  ArrowLeft,
  Cake,
  Droplet,
  type LucideIcon,
} from "lucide-react";
import { Topbar } from "@/components/layout/topbar";
import { IdStamp } from "@/components/ui/id-stamp";
import { StatusBadge } from "@/components/ui/status-badge";
import { PageLoading } from "@/components/ui/spinner";
import { useStudent } from "@/lib/hooks/use-students";
import { formatDate, initials } from "@/lib/utils/format";

export default function StudentProfilePage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const { data: student, isLoading, isError } = useStudent(id);

  if (isLoading) return <PageLoading />;

  if (isError || !student) {
    return (
      <div className="px-8 py-10">
        <p className="text-sm text-[var(--color-brick-700)]">
          Student not found, or you don&apos;t have access to view this record.
        </p>
        <Link href="/students" className="text-sm text-[var(--color-navy-700)] underline mt-3 inline-block">
          ← Back to all students
        </Link>
      </div>
    );
  }

  return (
    <>
      <Topbar
        title={student.full_name}
        description={`${student.admission_number} · Admitted ${student.admission_year}`}
        actions={
          <>
            <Link href="/students" className="btn btn-secondary">
              <ArrowLeft className="w-4 h-4" />
              Back
            </Link>
            <Link href={`/students/${id}/documents`} className="btn btn-secondary">
              <FolderOpen className="w-4 h-4" />
              Documents
            </Link>
            <Link href={`/students/${id}/edit`} className="btn btn-primary">
              <Pencil className="w-4 h-4" />
              Edit
            </Link>
          </>
        }
      />

      <div className="px-8 py-6 max-w-5xl space-y-6">
        {/* ── Identity card ─────────────────────────────────────────────── */}
        <section className="card p-6 flex flex-col sm:flex-row sm:items-center gap-5">
          <div className="w-16 h-16 rounded-full bg-[var(--color-navy-100)] text-[var(--color-navy-800)] text-xl font-semibold flex items-center justify-center shrink-0 font-display">
            {initials(student.full_name)}
          </div>

          <div className="flex-1 min-w-0">
            <div className="flex flex-wrap items-center gap-2.5 mb-1.5">
              <h2 className="font-display text-xl font-600 text-[var(--color-navy-900)]">
                {student.full_name}
              </h2>
              <StatusBadge status={student.status} />
            </div>
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-sm text-[var(--color-warmgray-700)]">
              <span className="flex items-center gap-1.5">
                Roll No. <IdStamp>{student.roll_number}</IdStamp>
              </span>
              <span className="flex items-center gap-1.5">
                <Cake className="w-3.5 h-3.5" /> {student.age} years old
              </span>
              <span className="flex items-center gap-1.5">
                <Droplet className="w-3.5 h-3.5" /> {student.blood_group}
              </span>
            </div>
          </div>
        </section>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* ── Personal details ──────────────────────────────────────────── */}
          <section className="card p-6">
            <h3 className="font-display text-base font-600 text-[var(--color-navy-900)] mb-4">
              Personal Details
            </h3>
            <dl className="space-y-3 text-sm">
              <Row label="Father's Name" value={student.father_name} />
              <Row label="Mother's Name" value={student.mother_name} />
              <Row label="Date of Birth" value={formatDate(student.date_of_birth)} />
              <Row label="Gender" value={student.gender} capitalize />
              <Row label="Category" value={student.category.toUpperCase()} />
              <Row
                label="Registration No."
                value={student.reg_number ?? "Not yet assigned"}
              />
            </dl>
          </section>

          {/* ── Contact & address ─────────────────────────────────────────── */}
          <section className="card p-6">
            <h3 className="font-display text-base font-600 text-[var(--color-navy-900)] mb-4">
              Contact &amp; Address
            </h3>
            <dl className="space-y-3 text-sm">
              <Row icon={Mail} label="Email" value={student.email} />
              <Row icon={Phone} label="Mobile" value={student.phone} />
              {student.alt_mobile && (
                <Row icon={Phone} label="Alternate" value={student.alt_mobile} />
              )}
              <Row
                icon={MapPin}
                label="Address"
                value={`${student.address}, ${student.district}, ${student.state} - ${student.pincode}`}
              />
            </dl>
          </section>

          {/* ── Academic placement ────────────────────────────────────────── */}
          <section className="card p-6 lg:col-span-2">
            <h3 className="font-display text-base font-600 text-[var(--color-navy-900)] mb-4">
              Academic Placement
            </h3>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
              <MiniStat label="Admission No." value={student.admission_number} mono />
              <MiniStat label="Roll No." value={student.roll_number} mono />
              <MiniStat label="Admission Year" value={String(student.admission_year)} />
              <MiniStat
                label="Member Since"
                value={formatDate(student.created_at)}
              />
            </div>
          </section>
        </div>
      </div>
    </>
  );
}

function Row({
  icon: Icon,
  label,
  value,
  capitalize,
}: {
  icon?: LucideIcon;
  label: string;
  value: string;
  capitalize?: boolean;
}) {
  return (
    <div className="flex items-start gap-3">
      {Icon && (
        <Icon className="w-4 h-4 text-[var(--color-warmgray-500)] mt-0.5 shrink-0" />
      )}
      <div className="min-w-0">
        <dt className="text-xs text-[var(--color-warmgray-500)]">{label}</dt>
        <dd className={`text-[var(--color-warmgray-900)] ${capitalize ? "capitalize" : ""}`}>
          {value}
        </dd>
      </div>
    </div>
  );
}

function MiniStat({
  label,
  value,
  mono,
}: {
  label: string;
  value: string;
  mono?: boolean;
}) {
  return (
    <div className="bg-[var(--color-navy-50)] rounded-[var(--radius-card)] px-3.5 py-3">
      <div className="text-xs text-[var(--color-warmgray-500)] mb-1">{label}</div>
      <div
        className={`text-sm font-semibold text-[var(--color-navy-900)] ${
          mono ? "font-mono-id" : ""
        }`}
      >
        {value}
      </div>
    </div>
  );
}
