import { STATUS_LABELS, type StudentStatus } from "@/types/student";
import { cn } from "@/lib/utils/cn";

export function StatusBadge({ status }: { status: StudentStatus }) {
  return (
    <span className={cn("badge", `badge-${status}`)}>{STATUS_LABELS[status]}</span>
  );
}