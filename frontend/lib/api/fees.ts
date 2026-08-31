/**
 * lib/api/fees.ts
 * ─────────────────
 * Typed wrapper functions for every Fee Management endpoint.
 */

import { apiClient } from "./client";
import type {
  FeeCategory,
  FeeCategoryCreatePayload,
  FeeStructure,
  FeeStructureCreatePayload,
  FeeLedgerEntry,
  FeePayment,
  FeePaymentCreatePayload,
  DuesSummaryEntry,
} from "@/types/fee";
import type { PaginationMeta } from "@/types/student";

// ── Fee Categories ───────────────────────────────────────────────────────────

export async function listFeeCategories(activeOnly = true): Promise<FeeCategory[]> {
  const res = await apiClient.get("/fees/categories", {
    params: { active_only: activeOnly },
  });
  return res.data as FeeCategory[];
}

export async function createFeeCategory(
  payload: FeeCategoryCreatePayload
): Promise<FeeCategory> {
  const res = await apiClient.post("/fees/categories", payload);
  return res.data as FeeCategory;
}

// ── Fee Structures ────────────────────────────────────────────────────────────

export interface FeeStructureListParams {
  course_id?: string;
  semester_id?: string;
  academic_year?: number;
  active_only?: boolean;
}

export async function listFeeStructures(
  params: FeeStructureListParams = {}
): Promise<FeeStructure[]> {
  const res = await apiClient.get("/fees/structures", { params });
  return res.data as FeeStructure[];
}

export async function createFeeStructure(
  payload: FeeStructureCreatePayload,
  createdBy: string
): Promise<FeeStructure> {
  const res = await apiClient.post("/fees/structures", payload, {
    params: { created_by: createdBy },
  });
  return res.data as FeeStructure;
}

export async function deactivateFeeStructure(id: string): Promise<void> {
  await apiClient.delete(`/fees/structures/${id}`);
}

// ── Fee Ledger ────────────────────────────────────────────────────────────────

export async function getStudentLedger(studentId: string): Promise<FeeLedgerEntry[]> {
  const res = await apiClient.get(`/fees/ledger/student/${studentId}`);
  return res.data as FeeLedgerEntry[];
}

export interface BulkGenerateLedgerPayload {
  semester_id: string;
  batch_id: string;
  academic_year: number;
  created_by: string;
}

export async function bulkGenerateLedger(
  payload: BulkGenerateLedgerPayload
): Promise<{ created: number; skipped: number; total_students: number; total_structures: number }> {
  const res = await apiClient.post("/fees/ledger/generate", payload);
  return res.data;
}

// ── Payments ──────────────────────────────────────────────────────────────────

export async function recordPayment(
  payload: FeePaymentCreatePayload
): Promise<FeePayment> {
  const res = await apiClient.post("/fees/payments", payload);
  return res.data as FeePayment;
}

export async function getPayment(id: string): Promise<FeePayment> {
  const res = await apiClient.get(`/fees/payments/${id}`);
  return res.data as FeePayment;
}

export async function reversePayment(
  id: string,
  reversalReason: string,
  reversedBy: string
): Promise<FeePayment> {
  const res = await apiClient.patch(`/fees/payments/${id}/reverse`, {
    reversal_reason: reversalReason,
    reversed_by: reversedBy,
  });
  return res.data as FeePayment;
}

// ── Reports ───────────────────────────────────────────────────────────────────

export interface DuesReportParams {
  dept_id?: string;
  batch_id?: string;
  semester_id?: string;
  page?: number;
  limit?: number;
}

export async function getDuesReport(
  params: DuesReportParams = {}
): Promise<{ items: DuesSummaryEntry[]; pagination: PaginationMeta }> {
  const res = await apiClient.get("/fees/reports/dues", { params });
  return {
    items: res.data as DuesSummaryEntry[],
    pagination: (res as unknown as { pagination: PaginationMeta }).pagination,
  };
}

export interface CollectionSummary {
  total_collected: number;
  total_transactions: number;
  by_payment_mode: { payment_mode: PaymentModeRow }[];
  from_date: string | null;
  to_date: string | null;
}

type PaymentModeRow = unknown; // backend returns raw grouped rows; kept loose intentionally

export async function getCollectionReport(
  fromDate?: string,
  toDate?: string
): Promise<CollectionSummary> {
  const res = await apiClient.get("/fees/reports/collection", {
    params: { from_date: fromDate, to_date: toDate },
  });
  return res.data as CollectionSummary;
}