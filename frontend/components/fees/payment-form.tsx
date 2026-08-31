"use client";

import { useState } from "react";
import { IndianRupee, Loader2 } from "lucide-react";
import { Field } from "@/components/ui/field";
import { useRecordPayment } from "@/lib/hooks/use-fees";
import { ApiError } from "@/lib/api/client";
import { formatINR } from "@/lib/utils/format";
import type { FeeLedgerEntry, PaymentMode } from "@/types/fee";
import { PAYMENT_MODE_LABELS } from "@/types/fee";

const PAYMENT_MODES: PaymentMode[] = ["cash", "online", "upi", "neft", "cheque", "demand_draft"];

interface PaymentFormProps {
  ledgerEntry: FeeLedgerEntry;
  studentId: string;
  onSuccess?: () => void;
  onCancel?: () => void;
}

export function PaymentForm({ ledgerEntry, studentId, onSuccess, onCancel }: PaymentFormProps) {
  const recordPayment = useRecordPayment(studentId);

  const [amount, setAmount] = useState(String(ledgerEntry.balance));
  const [mode, setMode] = useState<PaymentMode>("cash");
  const [transactionRef, setTransactionRef] = useState("");
  const [chequeNumber, setChequeNumber] = useState("");
  const [ddNumber, setDdNumber] = useState("");
  const [bankName, setBankName] = useState("");
  const [error, setError] = useState<string | null>(null);

  const needsTransactionRef = mode === "online" || mode === "neft" || mode === "upi";
  const needsCheque = mode === "cheque";
  const needsDd = mode === "demand_draft";

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await recordPayment.mutateAsync({
        ledger_id: ledgerEntry.id,
        amount: parseFloat(amount),
        payment_mode: mode,
        transaction_ref: needsTransactionRef ? transactionRef : undefined,
        cheque_number: needsCheque ? chequeNumber : undefined,
        dd_number: needsDd ? ddNumber : undefined,
        bank_name: needsCheque || needsDd ? bankName : undefined,
        recorded_by: "admin",
      });
      onSuccess?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to record payment");
    }
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      {error && (
        <div className="rounded-[var(--radius-card)] border border-[var(--color-brick)] bg-[var(--color-brick-dim)] px-3 py-2 text-sm text-[var(--color-brick-700)]">
          {error}
        </div>
      )}

      <div className="bg-[var(--color-navy-50)] rounded-[var(--radius-card)] px-4 py-3 flex items-center justify-between text-sm">
        <span className="text-[var(--color-warmgray-700)]">Outstanding balance</span>
        <span className="font-mono-id font-semibold text-[var(--color-navy-900)]">
          {formatINR(ledgerEntry.balance)}
        </span>
      </div>

      <Field label="Amount to pay" htmlFor="pay-amount" required>
        <div className="relative">
          <IndianRupee className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-[var(--color-warmgray-500)]" />
          <input
            id="pay-amount"
            type="number"
            step="0.01"
            min="0.01"
            max={ledgerEntry.balance}
            className="input-field pl-9"
            value={amount}
            onChange={(e) => setAmount(e.target.value)}
            required
          />
        </div>
      </Field>

      <Field label="Payment mode" htmlFor="pay-mode" required>
        <select
          id="pay-mode"
          className="input-field"
          value={mode}
          onChange={(e) => setMode(e.target.value as PaymentMode)}
        >
          {PAYMENT_MODES.map((m) => (
            <option key={m} value={m}>
              {PAYMENT_MODE_LABELS[m]}
            </option>
          ))}
        </select>
      </Field>

      {needsTransactionRef && (
        <Field label="Transaction reference" htmlFor="txn-ref" required>
          <input
            id="txn-ref"
            className="input-field"
            placeholder="UPI20240920005"
            value={transactionRef}
            onChange={(e) => setTransactionRef(e.target.value)}
            required
          />
        </Field>
      )}

      {needsCheque && (
        <>
          <Field label="Cheque number" htmlFor="cheque-num" required>
            <input
              id="cheque-num"
              className="input-field"
              value={chequeNumber}
              onChange={(e) => setChequeNumber(e.target.value)}
              required
            />
          </Field>
          <Field label="Bank name" htmlFor="bank-name">
            <input
              id="bank-name"
              className="input-field"
              value={bankName}
              onChange={(e) => setBankName(e.target.value)}
            />
          </Field>
        </>
      )}

      {needsDd && (
        <>
          <Field label="Demand draft number" htmlFor="dd-num" required>
            <input
              id="dd-num"
              className="input-field"
              value={ddNumber}
              onChange={(e) => setDdNumber(e.target.value)}
              required
            />
          </Field>
          <Field label="Bank name" htmlFor="dd-bank-name">
            <input
              id="dd-bank-name"
              className="input-field"
              value={bankName}
              onChange={(e) => setBankName(e.target.value)}
            />
          </Field>
        </>
      )}

      <div className="flex items-center justify-end gap-2 pt-2">
        {onCancel && (
          <button type="button" onClick={onCancel} className="btn btn-secondary">
            Cancel
          </button>
        )}
        <button type="submit" className="btn btn-primary" disabled={recordPayment.isPending}>
          {recordPayment.isPending && <Loader2 className="w-4 h-4 animate-spin" />}
          Record Payment
        </button>
      </div>
    </form>
  );
}