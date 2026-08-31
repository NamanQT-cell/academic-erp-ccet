"use client";

import { Trash2 } from "lucide-react";
import { useFeeCategories, useDeactivateFeeStructure } from "@/lib/hooks/use-fees";
import { formatDate, formatINR } from "@/lib/utils/format";
import type { FeeStructure } from "@/types/fee";

export function FeeStructureTable({ structures }: { structures: FeeStructure[] }) {
  const { data: categories } = useFeeCategories();
  const deactivate = useDeactivateFeeStructure();

  const categoryName = (id: string) =>
    categories?.find((c) => c.id === id)?.name ?? id.slice(0, 8);

  if (structures.length === 0) {
    return (
      <div className="card p-10 text-center text-sm text-[var(--color-warmgray-500)]">
        No fee structures configured yet. Create one using the form above.
      </div>
    );
  }

  return (
    <div className="card overflow-hidden">
      <table className="table-ledger">
        <thead>
          <tr>
            <th>Category</th>
            <th>Academic Year</th>
            <th>Amount</th>
            <th>Fine / Day</th>
            <th>Due Date</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {structures.map((s) => (
            <tr key={s.id}>
              <td className="font-medium text-[var(--color-navy-900)]">
                {categoryName(s.fee_cat_id)}
              </td>
              <td>{s.academic_year}</td>
              <td className="font-mono-id">{formatINR(s.amount)}</td>
              <td className="font-mono-id text-[var(--color-warmgray-500)]">
                {formatINR(s.fine_per_day)}
              </td>
              <td>{formatDate(s.due_date)}</td>
              <td className="text-right">
                <button
                  onClick={() => deactivate.mutate(s.id)}
                  className="btn btn-danger !py-1 !px-2"
                  disabled={deactivate.isPending}
                  aria-label="Deactivate fee structure"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}