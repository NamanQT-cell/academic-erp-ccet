import { Loader2 } from "lucide-react";
import { cn } from "@/lib/utils/cn";

export function Spinner({ className }: { className?: string }) {
  return <Loader2 className={cn("animate-spin", className)} />;
}

export function PageLoading() {
  return (
    <div className="flex items-center justify-center py-24 text-[var(--color-warmgray-500)]">
      <Spinner className="w-6 h-6 mr-2" />
      <span className="text-sm">Loading…</span>
    </div>
  );
}
