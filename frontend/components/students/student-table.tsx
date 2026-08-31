"use client";

import Link from "next/link";
import { FileQuestion } from "lucide-react";
import { IdStamp } from "@/components/ui/id-stamp";
import { StatusBadge } from "@/components/ui/status-badge";
import { initials } from "@/lib/utils/format";
import type { StudentListItem } from "@/types/student";

interface StudentTableProps {
  students: StudentListItem[];
}

export function StudentTable({ students }: StudentTableProps) {
  if (students.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center py-20 text-center">
        <FileQuestion className="w-10 h-10 text-[var(--color-warmgray-300)] mb-3" strokeWidth={1.5} />
        <p className="text-sm font-medium text-[var(--color-warmgray-700)]">
          No students match these filters
        </p>
        <p className="text-xs text-[var(--color-warmgray-500)] mt-1">
          Try adjusting your search or filters
        </p>
      </div>
    );
  }

  return (
    <div className="card overflow-hidden">
      <table className="table-ledger">
        <thead>
          <tr>
            <th>Student</th>
            <th>Roll Number</th>
            <th>Admission No.</th>
            <th>Contact</th>
            <th>Status</th>
          </tr>
        </thead>
        <tbody>
          {students.map((s) => (
            <tr key={s.id}>
              <td>
                <Link
                  href={`/students/${s.id}`}
                  className="flex items-center gap-3 group"
                >
                  <span className="w-8 h-8 rounded-full bg-[var(--color-navy-100)] text-[var(--color-navy-800)] text-xs font-semibold flex items-center justify-center shrink-0">
                    {initials(s.full_name)}
                  </span>
                  <span>
                    <span className="block font-medium text-[var(--color-navy-900)] group-hover:underline">
                      {s.full_name}
                    </span>
                    <span className="block text-xs text-[var(--color-warmgray-500)] capitalize">
                      {s.gender} · {s.category.toUpperCase()}
                    </span>
                  </span>
                </Link>
              </td>
              <td>
                <IdStamp>{s.roll_number}</IdStamp>
              </td>
              <td className="font-mono-id text-xs text-[var(--color-warmgray-700)]">
                {s.admission_number}
              </td>
              <td>
                <span className="block text-xs">{s.email}</span>
                <span className="block text-xs text-[var(--color-warmgray-500)]">
                  {s.phone}
                </span>
              </td>
              <td>
                <StatusBadge status={s.status} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
