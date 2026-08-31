"use client";

import { useState } from "react";
import Link from "next/link";
import { Search, ArrowLeft } from "lucide-react";
import { Topbar } from "@/components/layout/topbar";
import { IdStamp } from "@/components/ui/id-stamp";
import { PageLoading } from "@/components/ui/spinner";
import { LedgerCard } from "@/components/fees/ledger-card";
import { useStudentList } from "@/lib/hooks/use-students";
import { useStudentLedger } from "@/lib/hooks/use-fees";
import { formatINR } from "@/lib/utils/format";
import { initials } from "@/lib/utils/format";

export default function StudentLedgerPage() {
  const [search, setSearch] = useState("");
  const [selectedStudentId, setSelectedStudentId] = useState<string | null>(null);

  const { data: searchResults, isLoading: isSearching } = useStudentList({
    search: search.length >= 2 ? search : undefined,
    limit: 8,
  });

  const { data: ledgerEntries, isLoading: isLoadingLedger } = useStudentLedger(
    selectedStudentId ?? undefined
  );

  const selectedStudent = searchResults?.items.find((s) => s.id === selectedStudentId);

  const totalBalance =
    ledgerEntries?.reduce((sum, e) => sum + e.balance, 0) ?? 0;

  return (
    <>
      <Topbar
        title="Student Fee Ledger"
        description="Search for a student to view their fee ledger and record payments"
        actions={
          <Link href="/fees" className="btn btn-secondary">
            <ArrowLeft className="w-4 h-4" />
            Back
          </Link>
        }
      />

      <div className="px-8 py-6 max-w-3xl space-y-6">
        {/* ── Search ────────────────────────────────────────────────────── */}
        <div className="relative">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-[var(--color-warmgray-500)]" />
          <input
            type="text"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setSelectedStudentId(null);
            }}
            placeholder="Search by name, roll number, or admission number…"
            className="input-field pl-9"
            autoFocus
          />
        </div>

        {/* ── Search results dropdown-style list ───────────────────────── */}
        {search.length >= 2 && !selectedStudentId && (
          <div className="card divide-y divide-[var(--color-warmgray-200)] overflow-hidden">
            {isSearching && (
              <div className="px-5 py-4 text-sm text-[var(--color-warmgray-500)]">
                Searching…
              </div>
            )}
            {!isSearching && searchResults?.items.length === 0 && (
              <div className="px-5 py-4 text-sm text-[var(--color-warmgray-500)]">
                No students found matching &quot;{search}&quot;
              </div>
            )}
            {searchResults?.items.map((s) => (
              <button
                key={s.id}
                onClick={() => setSelectedStudentId(s.id)}
                className="w-full flex items-center gap-3 px-5 py-3 text-left hover:bg-[var(--color-navy-50)] transition-colors"
              >
                <span className="w-8 h-8 rounded-full bg-[var(--color-navy-100)] text-[var(--color-navy-800)] text-xs font-semibold flex items-center justify-center shrink-0">
                  {initials(s.full_name)}
                </span>
                <span className="flex-1 min-w-0">
                  <span className="block text-sm font-medium text-[var(--color-navy-900)]">
                    {s.full_name}
                  </span>
                  <span className="block text-xs text-[var(--color-warmgray-500)]">
                    {s.admission_number}
                  </span>
                </span>
                <IdStamp>{s.roll_number}</IdStamp>
              </button>
            ))}
          </div>
        )}

        {/* ── Selected student ledger ──────────────────────────────────── */}
        {selectedStudent && (
          <div className="space-y-5">
            <div className="card p-5 flex items-center justify-between">
              <div className="flex items-center gap-3">
                <span className="w-10 h-10 rounded-full bg-[var(--color-navy-100)] text-[var(--color-navy-800)] text-sm font-semibold flex items-center justify-center">
                  {initials(selectedStudent.full_name)}
                </span>
                <div>
                  <div className="font-display text-base font-600 text-[var(--color-navy-900)]">
                    {selectedStudent.full_name}
                  </div>
                  <div className="flex items-center gap-2 mt-0.5">
                    <IdStamp>{selectedStudent.roll_number}</IdStamp>
                    <span className="text-xs text-[var(--color-warmgray-500)]">
                      {selectedStudent.admission_number}
                    </span>
                  </div>
                </div>
              </div>
              <div className="text-right">
                <div className="text-xs text-[var(--color-warmgray-500)]">
                  Total Outstanding
                </div>
                <div
                  className={`font-mono-id text-xl font-semibold ${
                    totalBalance > 0
                      ? "text-[var(--color-brick-700)]"
                      : "text-[var(--color-forest-700)]"
                  }`}
                >
                  {formatINR(totalBalance)}
                </div>
              </div>
              <button
                onClick={() => {
                  setSelectedStudentId(null);
                  setSearch("");
                }}
                className="btn btn-secondary !text-xs !py-1.5 ml-3"
              >
                Change Student
              </button>
            </div>

            {isLoadingLedger && <PageLoading />}

            {!isLoadingLedger && ledgerEntries && ledgerEntries.length === 0 && (
              <div className="card p-8 text-center text-sm text-[var(--color-warmgray-500)]">
                No fee ledger entries found for this student. Generate the ledger
                from Fee Structure Setup first.
              </div>
            )}

            {!isLoadingLedger &&
              ledgerEntries?.map((entry) => (
                <LedgerCard key={entry.id} entry={entry} studentId={selectedStudent.id} />
              ))}
          </div>
        )}

        {!search && !selectedStudentId && (
          <div className="text-center py-16 text-sm text-[var(--color-warmgray-500)]">
            Start typing to search for a student
          </div>
        )}
      </div>
    </>
  );
}