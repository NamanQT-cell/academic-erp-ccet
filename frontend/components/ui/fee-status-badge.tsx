import { FEE_STATUS_LABELS, type FeeStatus } from "@/types/fee";
import { cn } from "@/lib/utils/cn";

const STATUS_CLASS: Record<FeeStatus, string> = {
  paid: "badge-active",
  partial: "badge-suspended",
  unpaid: "badge-passout",
  overdue: "badge-cancelled",
  waived: "badge-passout",
};

export function FeeStatusBadge({ status }: { status: FeeStatus }) {
  return (
    <span className={cn("badge", STATUS_CLASS[status])}>
      {FEE_STATUS_LABELS[status]}
    </span>
  );
}