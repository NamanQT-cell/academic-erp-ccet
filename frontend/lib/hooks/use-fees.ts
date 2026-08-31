"use client";

/**
 * lib/hooks/use-fees.ts
 * ───────────────────────
 * TanStack Query hooks wrapping the fee API functions.
 */

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  listFeeCategories,
  createFeeCategory,
  listFeeStructures,
  createFeeStructure,
  deactivateFeeStructure,
  getStudentLedger,
  bulkGenerateLedger,
  recordPayment,
  reversePayment,
  getDuesReport,
  getCollectionReport,
  type FeeStructureListParams,
  type BulkGenerateLedgerPayload,
  type DuesReportParams,
} from "@/lib/api/fees";
import type {
  FeeCategoryCreatePayload,
  FeeStructureCreatePayload,
  FeePaymentCreatePayload,
} from "@/types/fee";

const KEYS = {
  categories: ["fees", "categories"] as const,
  structures: (params: FeeStructureListParams) => ["fees", "structures", params] as const,
  ledger: (studentId: string) => ["fees", "ledger", studentId] as const,
  duesReport: (params: DuesReportParams) => ["fees", "dues-report", params] as const,
  collectionReport: (from?: string, to?: string) =>
    ["fees", "collection-report", from, to] as const,
};

// ── Categories ────────────────────────────────────────────────────────────────

export function useFeeCategories(activeOnly = true) {
  return useQuery({
    queryKey: KEYS.categories,
    queryFn: () => listFeeCategories(activeOnly),
  });
}

export function useCreateFeeCategory() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: FeeCategoryCreatePayload) => createFeeCategory(payload),
    onSuccess: () => qc.invalidateQueries({ queryKey: KEYS.categories }),
  });
}

// ── Structures ────────────────────────────────────────────────────────────────

export function useFeeStructures(params: FeeStructureListParams = {}) {
  return useQuery({
    queryKey: KEYS.structures(params),
    queryFn: () => listFeeStructures(params),
  });
}

export function useCreateFeeStructure() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      payload,
      createdBy,
    }: {
      payload: FeeStructureCreatePayload;
      createdBy: string;
    }) => createFeeStructure(payload, createdBy),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["fees", "structures"] }),
  });
}

export function useDeactivateFeeStructure() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => deactivateFeeStructure(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["fees", "structures"] }),
  });
}

// ── Ledger ────────────────────────────────────────────────────────────────────

export function useStudentLedger(studentId: string | undefined) {
  return useQuery({
    queryKey: KEYS.ledger(studentId ?? ""),
    queryFn: () => getStudentLedger(studentId as string),
    enabled: Boolean(studentId),
  });
}

export function useBulkGenerateLedger() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: BulkGenerateLedgerPayload) => bulkGenerateLedger(payload),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["fees", "ledger"] }),
  });
}

// ── Payments ──────────────────────────────────────────────────────────────────

export function useRecordPayment(studentId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: FeePaymentCreatePayload) => recordPayment(payload),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: KEYS.ledger(studentId) });
      qc.invalidateQueries({ queryKey: ["fees", "dues-report"] });
    },
  });
}

export function useReversePayment(studentId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      paymentId,
      reason,
      reversedBy,
    }: {
      paymentId: string;
      reason: string;
      reversedBy: string;
    }) => reversePayment(paymentId, reason, reversedBy),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: KEYS.ledger(studentId) });
      qc.invalidateQueries({ queryKey: ["fees", "dues-report"] });
    },
  });
}

// ── Reports ───────────────────────────────────────────────────────────────────

export function useDuesReport(params: DuesReportParams) {
  return useQuery({
    queryKey: KEYS.duesReport(params),
    queryFn: () => getDuesReport(params),
  });
}

export function useCollectionReport(fromDate?: string, toDate?: string) {
  return useQuery({
    queryKey: KEYS.collectionReport(fromDate, toDate),
    queryFn: () => getCollectionReport(fromDate, toDate),
  });
}