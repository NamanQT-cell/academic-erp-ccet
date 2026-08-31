import { CheckCircle2, XCircle, AlertTriangle } from "lucide-react";
import type { CSVUploadResult } from "@/types/attendance";

export function UploadResultPanel({ result }: { result: CSVUploadResult }) {
  const hasErrors = result.error_rows > 0;

  return (
    <div className="card overflow-hidden">
      <div
        className={`px-5 py-4 flex items-center gap-3 ${
          hasErrors
            ? "bg-[var(--color-amber-dim)]"
            : "bg-[var(--color-forest-dim)]"
        }`}
      >
        {hasErrors ? (
          <AlertTriangle className="w-5 h-5 text-[var(--color-amber)] shrink-0" />
        ) : (
          <CheckCircle2 className="w-5 h-5 text-[var(--color-forest-700)] shrink-0" />
        )}
        <div>
          <div className="text-sm font-semibold text-[var(--color-navy-900)]">
            {result.file_name}
          </div>
          <div className="text-xs text-[var(--color-warmgray-700)]">
            {result.success_rows} of {result.total_rows} row
            {result.total_rows === 1 ? "" : "s"} imported successfully
            {hasErrors && ` · ${result.error_rows} failed`}
          </div>
        </div>
      </div>

      {hasErrors && (
        <div className="divide-y divide-[var(--color-warmgray-200)] max-h-80 overflow-y-auto">
          {result.errors.map((err, i) => (
            <div key={i} className="px-5 py-2.5 flex items-start gap-2.5 text-sm">
              <XCircle className="w-4 h-4 text-[var(--color-brick)] shrink-0 mt-0.5" />
              <div>
                <span className="font-mono-id text-xs text-[var(--color-warmgray-500)]">
                  Row {err.row}
                  {err.admission_number && ` · ${err.admission_number}`}
                </span>
                <div className="text-[var(--color-warmgray-900)]">{err.error}</div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}