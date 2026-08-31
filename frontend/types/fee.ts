/**
 * types/fee.ts
 * ─────────────
 * TypeScript interfaces mirroring app/schemas/fee.py exactly.
 */

export type FeeStatus = "unpaid" | "partial" | "paid" | "overdue" | "waived";

export type PaymentMode =
  | "cash" | "online" | "demand_draft" | "cheque" | "neft" | "upi";

export interface FeeCategory {
  id: string;
  name: string;
  code: string;
  description: string | null;
  is_mandatory: boolean;
  is_active: boolean;
  display_order: number;
  created_at: string;
}

export interface FeeCategoryCreatePayload {
  name: string;
  code: string;
  description?: string;
  is_mandatory?: boolean;
  display_order?: number;
}

export interface FeeStructure {
  id: string;
  fee_cat_id: string;
  course_id: string;
  semester_id: string;
  academic_year: number;
  amount: number;
  fine_per_day: number;
  due_date: string;
  is_active: boolean;
  remarks: string | null;
  created_by: string | null;
  created_at: string;
}

export interface FeeStructureCreatePayload {
  fee_cat_id: string;
  course_id: string;
  semester_id: string;
  academic_year: number;
  amount: number;
  fine_per_day?: number;
  due_date: string;
  remarks?: string;
}

export interface FeePayment {
  id: string;
  ledger_id: string;
  amount: number;
  payment_mode: PaymentMode;
  transaction_ref: string | null;
  receipt_number: string;
  bank_name: string | null;
  cheque_number: string | null;
  dd_number: string | null;
  paid_at: string;
  recorded_by: string;
  is_reversed: boolean;
  reversal_reason: string | null;
  receipt_path: string | null;
  created_at: string;
}

export interface FeeLedgerEntry {
  id: string;
  student_id: string;
  fee_structure_id: string;
  amount_due: number;
  amount_paid: number;
  fine_amount: number;
  waived_amount: number;
  balance: number;
  status: FeeStatus;
  due_date: string;
  waiver_reason: string | null;
  waived_by: string | null;
  created_at: string;
  updated_at: string;
  payments: FeePayment[];
}

export interface FeePaymentCreatePayload {
  ledger_id: string;
  amount: number;
  payment_mode: PaymentMode;
  transaction_ref?: string;
  bank_name?: string;
  cheque_number?: string;
  dd_number?: string;
  recorded_by: string;
}

export interface DuesSummaryEntry {
  student_id: string;
  admission_number: string;
  full_name: string;
  dept_name: string;
  batch_name: string;
  total_due: number;
  total_paid: number;
  total_fine: number;
  total_balance: number;
  pending_items: number;
}

export const FEE_STATUS_LABELS: Record<FeeStatus, string> = {
  unpaid: "Unpaid",
  partial: "Partially Paid",
  paid: "Paid",
  overdue: "Overdue",
  waived: "Waived",
};

export const PAYMENT_MODE_LABELS: Record<PaymentMode, string> = {
  cash: "Cash",
  online: "Online",
  demand_draft: "Demand Draft",
  cheque: "Cheque",
  neft: "NEFT",
  upi: "UPI",
};