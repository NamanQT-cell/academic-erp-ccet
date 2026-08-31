"use client";

import { use } from "react";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { Topbar } from "@/components/layout/topbar";
import { DocumentManager } from "@/components/students/document-manager";
import { PageLoading } from "@/components/ui/spinner";
import { useStudent } from "@/lib/hooks/use-students";

export default function StudentDocumentsPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const { data: student, isLoading } = useStudent(id);

  if (isLoading) return <PageLoading />;
  if (!student) return null;

  return (
    <>
      <Topbar
        title={`Documents — ${student.full_name}`}
        description={`${student.admission_number} · Track and verify admission documents`}
        actions={
          <Link href={`/students/${id}`} className="btn btn-secondary">
            <ArrowLeft className="w-4 h-4" />
            Back to Profile
          </Link>
        }
      />
      <div className="px-8 py-6 max-w-2xl">
        <DocumentManager studentId={id} />
      </div>
    </>
  );
}
