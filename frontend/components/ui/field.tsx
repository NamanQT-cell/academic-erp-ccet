import type { ReactNode } from "react";
import { cn } from "@/lib/utils/cn";

interface FieldProps {
  label: string;
  htmlFor: string;
  error?: string;
  required?: boolean;
  hint?: string;
  children: ReactNode;
  className?: string;
}

export function Field({
  label,
  htmlFor,
  error,
  required,
  hint,
  children,
  className,
}: FieldProps) {
  return (
    <div className={cn("flex flex-col gap-1.5", className)}>
      <label
        htmlFor={htmlFor}
        className="text-sm font-medium text-[var(--color-warmgray-700)]"
      >
        {label}
        {required && <span className="text-[var(--color-brick)] ml-0.5">*</span>}
      </label>
      {children}
      {hint && !error && (
        <p className="text-xs text-[var(--color-warmgray-500)]">{hint}</p>
      )}
      {error && (
        <p className="text-xs font-medium text-[var(--color-brick-700)]">{error}</p>
      )}
    </div>
  );
}
