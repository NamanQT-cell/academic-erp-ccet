"use client";

import { use } from "react";
import { Topbar } from "@/components/layout/topbar";
import { StudentForm } from "@/components/students/student-form";
import { PageLoading } from "@/components/ui/spinner";
import { useStudent, useUpdateStudent } from "@/lib/hooks/use-students";
import type { StudentFormValues } from "@/lib/validation/student-schema";

export default function EditStudentPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const { data: student, isLoading } = useStudent(id);
  const updateStudent = useUpdateStudent(id);

  if (isLoading) return <PageLoading />;
  if (!student) return null;

  async function handleSubmit(values: StudentFormValues) {
    return updateStudent.mutateAsync({
      ...values,
      alt_mobile: values.alt_mobile || undefined,
      reg_number: values.reg_number || undefined,
    });
  }

  return (
    <>
      <Topbar
        title={`Edit — ${student.full_name}`}
        description={`${student.admission_number} · ${student.roll_number}`}
      />
      <div className="px-8 py-6 max-w-3xl">
        <StudentForm
          mode="edit"
          initialValues={{
            first_name: student.first_name,
            last_name: student.last_name,
            father_name: student.father_name,
            mother_name: student.mother_name,
            date_of_birth: student.date_of_birth.slice(0, 10),
            gender: student.gender,
            category: student.category,
            blood_group: student.blood_group,
            email: student.email,
            phone: student.phone,
            alt_mobile: student.alt_mobile ?? "",
            address: student.address,
            state: student.state,
            district: student.district,
            pincode: student.pincode,
            department_id: student.department_id,
            course_id: student.course_id,
            batch_id: student.batch_id,
            admission_year: student.admission_year,
            reg_number: student.reg_number ?? "",
          }}
          onSubmit={handleSubmit}
          submitLabel="Save Changes"
        />
      </div>
    </>
  );
}
