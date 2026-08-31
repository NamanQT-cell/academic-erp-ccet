import { z } from "zod";

/**
 * lib/validation/student-schema.ts
 * ──────────────────────────────────
 * Changes from original:
 *  - last_name is now optional
 *  - department_id → department_name (text)
 *  - course_id     → course_name (text)
 *  - batch_id      → batch_name (text, e.g. "CSE-A 2024")
 *  - roll_number   → new optional field
 */

const indianMobile = z
  .string()
  .trim()
  .regex(/^[6-9][0-9]{9}$/, "Enter a 10-digit number starting with 6-9");

const indianPincode = z
  .string()
  .trim()
  .regex(/^[1-9][0-9]{5}$/, "Enter a valid 6-digit PIN code");

function isAtLeast14(dateStr: string): boolean {
  const dob = new Date(dateStr);
  if (Number.isNaN(dob.getTime())) return false;
  const ageMs = Date.now() - dob.getTime();
  const ageYears = ageMs / (1000 * 60 * 60 * 24 * 365.25);
  return ageYears >= 14;
}

export const studentFormSchema = z
  .object({
    first_name:  z.string().trim().min(2, "Required").max(150),
    last_name:   z.string().trim().max(150).optional().or(z.literal("")),  // ← optional
    father_name: z.string().trim().min(2, "Required").max(150),
    mother_name: z.string().trim().min(2, "Required").max(150),
    date_of_birth: z
      .string()
      .min(1, "Required")
      .refine(isAtLeast14, "Student must be at least 14 years old"),
    gender: z.enum(["male", "female", "other"], { message: "Select a gender" }),
    category:    z.enum(["general", "obc", "sc", "st", "ews", "other"]),
    blood_group: z.enum(["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-", "unknown"]),

    email: z.string().trim().toLowerCase().email("Enter a valid email"),
    phone:     indianMobile,
    alt_mobile: z.union([indianMobile, z.literal("")]).optional(),

    address:  z.string().trim().min(5, "Required").max(500),
    state:    z.string().trim().min(2, "Required").max(60),
    district: z.string().trim().min(2, "Required").max(60),
    pincode:  indianPincode,

    // ── Academic placement — names instead of UUIDs ──────────────────────
    department_name: z.string().trim().min(2, "Select a department"),
    course_name:     z.string().trim().min(2, "Select a course"),
    batch_name:      z.string().trim().min(2, "Enter class / batch name"),
    roll_number:     z.string().trim().max(30).optional().or(z.literal("")),

    admission_year: z.coerce
      .number()
      .int()
      .min(2000, "Must be 2000 or later")
      .max(new Date().getFullYear() + 1),
    reg_number: z.string().trim().max(40).optional().or(z.literal("")),
  })
  .refine(
    (data) => data.phone !== data.alt_mobile || !data.alt_mobile,
    { message: "Alternate number must differ from primary phone", path: ["alt_mobile"] }
  );

export type StudentFormInput  = z.input<typeof studentFormSchema>;
export type StudentFormValues = z.output<typeof studentFormSchema>;