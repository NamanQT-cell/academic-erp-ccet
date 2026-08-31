"use client";

import { Topbar } from "@/components/layout/topbar";
import { StudentForm } from "@/components/students/student-form";
import { useCreateStudent } from "@/lib/hooks/use-students";
import type { StudentFormValues } from "@/lib/validation/student-schema";

export default function NewStudentPage() {
  const createStudent = useCreateStudent();

  async function handleSubmit(values: StudentFormValues) {
    return createStudent.mutateAsync({
      ...values,
      alt_mobile: values.alt_mobile || undefined,
      reg_number: values.reg_number || undefined,
    });
  }

  return (
    <>
      <Topbar
        title="New Admission"
        description="Register a new student. Admission and roll numbers are generated automatically."
      />
      <div className="px-8 py-6 max-w-3xl">
        <StudentForm mode="create" onSubmit={handleSubmit} />
      </div>
    </>
  );
}
