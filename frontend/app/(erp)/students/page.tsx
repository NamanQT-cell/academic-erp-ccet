"use client";

import { useState } from "react";
import Link from "next/link";
import { Plus, ChevronLeft, ChevronRight } from "lucide-react";
import { Topbar } from "@/components/layout/topbar";
import { StudentFilters } from "@/components/students/student-filters";
import { StudentTable } from "@/components/students/student-table";
import { PageLoading } from "@/components/ui/spinner";
import { useStudentList } from "@/lib/hooks/use-students";

export default function StudentsPage() {
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const limit = 20;

  const { data, isLoading, isError, error } = useStudentList({
    search: search || undefined,
    status: status || undefined,
    page,
    limit,
  });

  function handleSearchChange(value: string) {
    setSearch(value);
    setPage(1);
  }

  function handleStatusChange(value: string) {
    setStatus(value);
    setPage(1);
  }

  return (
    <>
      <Topbar
        title="Student Admissions"
        description="Search, review, and manage all student records"
        actions={
          <Link href="/students/new" className="btn btn-primary">
            <Plus className="w-4 h-4" />
            New Admission
          </Link>
        }
      />

      <div className="px-8 py-6 max-w-6xl">
        <StudentFilters
          search={search}
          onSearchChange={handleSearchChange}
          status={status}
          onStatusChange={handleStatusChange}
        />

        {isLoading && <PageLoading />}

        {isError && (
          <div className="rounded-[var(--radius-card)] border border-[var(--color-brick)] bg-[var(--color-brick-dim)] px-4 py-3 text-sm text-[var(--color-brick-700)]">
            {error instanceof Error ? error.message : "Failed to load students"}
          </div>
        )}

        {data && (
          <>
            <StudentTable students={data.items} />

            {data.pagination && data.pagination.pages > 1 && (
              <div className="flex items-center justify-between mt-5">
                <p className="text-xs text-[var(--color-warmgray-500)]">
                  Showing page {data.pagination.page} of {data.pagination.pages} —{" "}
                  {data.pagination.total} total student
                  {data.pagination.total === 1 ? "" : "s"}
                </p>
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                    disabled={page <= 1}
                    className="btn btn-secondary !px-2.5"
                    aria-label="Previous page"
                  >
                    <ChevronLeft className="w-4 h-4" />
                  </button>
                  <button
                    onClick={() => setPage((p) => p + 1)}
                    disabled={page >= data.pagination.pages}
                    className="btn btn-secondary !px-2.5"
                    aria-label="Next page"
                  >
                    <ChevronRight className="w-4 h-4" />
                  </button>
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </>
  );
}
