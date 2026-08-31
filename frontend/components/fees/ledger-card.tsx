"use client";

import { useState } from "react";
import { ChevronDown, ChevronUp, Receipt, Undo2 } from "lucide-react";
import { FeeStatusBadge } from "@/components/ui/fee-status-badge";
import { PaymentForm } from "@/components/fees/payment-form";
import { useReversePayment } from "@/lib/hooks/use-fees";
import { formatDate, formatDateTime, formatINR } from "@/lib/utils/format";
import { PAYMENT_MODE_LABELS } from "@/types/fee";
import type { FeeLedgerEntry } from "@/types/fee";

interface LedgerCardProps {
  entry: FeeLedgerEntry;
  studentId: string;
}

export function LedgerCard({ entry, studentId }: LedgerCardProps) {
  const [showPayments, setShowPayments] = useState(false);
  const [showPayForm, setShowPayForm] = useState(false);
  const reversePayment = useReversePayment(studentId);

  const canPay = entry.status !== "paid" && entry.status !== "waived";

  return (
    <div className="card overflow-hidden">
      <div className="p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <FeeStatusBadge status={entry.status} />
            <span className="text-xs text-[var(--color-warmgray-500)]">
              Due {formatDate(entry.due_date)}
            </span>
          </div>
          <div className="grid grid-cols-3 gap-x-6 gap-y-0.5 text-sm mt-2">
            <span className="text-[var(--color-warmgray-500)]">
              Due: <span className="font-mono-id text-[var(--color-warmgray-900)]">{formatINR(entry.amount_due)}</span>
            </span>
            <span className="text-[var(--color-warmgray-500)]">
              Paid: <span className="font-mono-id text-[var(--color-forest-700)]">{formatINR(entry.amount_paid)}</span>
            </span>
            {entry.fine_amount > 0 && (
              <span className="text-[var(--color-warmgray-500)]">
                Fine: <span className="font-mono-id text-[var(--color-brick-700)]">{formatINR(entry.fine_amount)}</span>
              </span>
            )}
          </div>
        </div>

        <div className="flex items-center gap-3">
          <div className="text-right">
            <div className="text-xs text-[var(--color-warmgray-500)]">Balance</div>
            <div className="font-mono-id text-lg font-semibold text-[var(--color-navy-900)]">
              {formatINR(entry.balance)}
            </div>
          </div>
          {canPay && (
            <button
              onClick={() => setShowPayForm((v) => !v)}
              className="btn btn-primary !text-xs !py-1.5"
            >
              Record Payment
            </button>
          )}
        </div>
      </div>

      {showPayForm && (
        <div className="border-t border-[var(--color-warmgray-200)] bg-[var(--color-navy-50)] p-5">
          <PaymentForm
            ledgerEntry={entry}
            studentId={studentId}
            onSuccess={() => setShowPayForm(false)}
            onCancel={() => setShowPayForm(false)}
          />
        </div>
      )}

      {entry.payments.length > 0 && (
        <div className="border-t border-[var(--color-warmgray-200)]">
          <button
            onClick={() => setShowPayments((v) => !v)}
            className="w-full flex items-center justify-between px-5 py-2.5 text-xs font-medium text-[var(--color-warmgray-700)] hover:bg-[var(--color-warmgray-100)] transition-colors"
          >
            <span className="flex items-center gap-1.5">
              <Receipt className="w-3.5 h-3.5" />
              {entry.payments.length} payment{entry.payments.length === 1 ? "" : "s"} recorded
            </span>
            {showPayments ? (
              <ChevronUp className="w-3.5 h-3.5" />
            ) : (
              <ChevronDown className="w-3.5 h-3.5" />
            )}
          </button>

          {showPayments && (
            <div className="divide-y divide-[var(--color-warmgray-200)]">
              {entry.payments.map((p) => (
                <div
                  key={p.id}
                  className="px-5 py-3 flex items-center justify-between text-sm"
                >
                  <div>
                    <span className="font-mono-id text-xs text-[var(--color-warmgray-500)]">
                      {p.receipt_number}
                    </span>
                    <div className="text-[var(--color-warmgray-700)] text-xs mt-0.5">
                      {PAYMENT_MODE_LABELS[p.payment_mode]} · {formatDateTime(p.paid_at)}
                      {p.is_reversed && (
                        <span className="text-[var(--color-brick-700)] ml-2">· Reversed</span>
                      )}
                    </div>
                  </div>
                  <div className="flex items-center gap-3">
                    <span className="font-mono-id font-medium text-[var(--color-navy-900)]">
                      {formatINR(p.amount)}
                    </span>
                    {!p.is_reversed && (
                      <button
                        onClick={() =>
                          reversePayment.mutate({
                            paymentId: p.id,
                            reason: "Reversed by admin",
                            reversedBy: "admin",
                          })
                        }
                        className="text-[var(--color-warmgray-500)] hover:text-[var(--color-brick-700)] transition-colors"
                        aria-label="Reverse payment"
                        title="Reverse this payment"
                      >
                        <Undo2 className="w-3.5 h-3.5" />
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}