"use client";

import { useRef, useState } from "react";
import { UploadCloud, FileSpreadsheet, Loader2, Info } from "lucide-react";
import { Topbar } from "@/components/layout/topbar";
import { Field } from "@/components/ui/field";
import { UploadResultPanel } from "@/components/attendance/upload-result-panel";
import { useUploadAttendanceCSV } from "@/lib/hooks/use-attendance";
import { ApiError } from "@/lib/api/client";

export default function AttendanceCsvUploadPage() {
  const [semesterId, setSemesterId] = useState("");
  const [facultyId, setFacultyId] = useState("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const upload = useUploadAttendanceCSV();

  function handleFilePick(file: File | undefined) {
    if (!file) return;
    if (!file.name.endsWith(".csv")) {
      setError("Only .csv files are accepted");
      return;
    }
    setError(null);
    setSelectedFile(file);
  }

  function handleDrop(e: React.DragEvent) {
    e.preventDefault();
    setIsDragging(false);
    handleFilePick(e.dataTransfer.files?.[0]);
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);

    if (!selectedFile) {
      setError("Please select a CSV file to upload");
      return;
    }
    if (!semesterId || !facultyId) {
      setError("Semester ID and Faculty ID are required");
      return;
    }

    try {
      await upload.mutateAsync({
        file: selectedFile,
        semesterId,
        facultyId,
      });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Upload failed");
    }
  }

  return (
    <>
      <Topbar
        title="Bulk Attendance Upload"
        description="Upload a CSV file to mark attendance for an entire class at once"
      />

      <div className="px-8 py-6 max-w-2xl space-y-6">
        {/* ── Format reference ─────────────────────────────────────────── */}
        <div className="card p-5 bg-[var(--color-navy-50)] border-[var(--color-navy-100)]">
          <div className="flex items-start gap-2.5">
            <Info className="w-4 h-4 text-[var(--color-navy-700)] shrink-0 mt-0.5" />
            <div className="text-sm">
              <p className="font-medium text-[var(--color-navy-900)] mb-2">
                CSV format required (with header row)
              </p>
              <pre className="font-mono-id text-xs bg-[var(--color-surface)] border border-[var(--color-warmgray-200)] rounded px-3 py-2.5 overflow-x-auto">
{`admission_number,subject_code,date,status
CO21001,CS701,2024-09-05,present
CO21002,CS701,2024-09-05,absent
CO21003,CS701,2024-09-05,medical_leave`}
              </pre>
              <p className="text-xs text-[var(--color-warmgray-700)] mt-2">
                Valid status values: <code className="font-mono-id">present</code>,{" "}
                <code className="font-mono-id">absent</code>,{" "}
                <code className="font-mono-id">leave</code>,{" "}
                <code className="font-mono-id">medical_leave</code>
              </p>
            </div>
          </div>
        </div>

        {/* ── Upload form ───────────────────────────────────────────────── */}
        <form onSubmit={handleSubmit} className="card p-6 space-y-5">
          {error && (
            <div className="rounded-[var(--radius-card)] border border-[var(--color-brick)] bg-[var(--color-brick-dim)] px-3 py-2 text-sm text-[var(--color-brick-700)]">
              {error}
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-5">
            <Field label="Semester ID" htmlFor="semester_id" required hint="UUID from semesters table">
              <input
                id="semester_id"
                className="input-field font-mono-id text-sm"
                placeholder="d1000000-0000-0000-0000-000000000007"
                value={semesterId}
                onChange={(e) => setSemesterId(e.target.value)}
                required
              />
            </Field>

            <Field label="Faculty ID" htmlFor="faculty_id" required hint="UUID of uploader">
              <input
                id="faculty_id"
                className="input-field font-mono-id text-sm"
                placeholder="f1000000-0000-0000-0000-000000000001"
                value={facultyId}
                onChange={(e) => setFacultyId(e.target.value)}
                required
              />
            </Field>
          </div>

          {/* ── Drop zone ──────────────────────────────────────────────── */}
          <div>
            <label className="text-sm font-medium text-[var(--color-warmgray-700)] block mb-1.5">
              CSV File <span className="text-[var(--color-brick)]">*</span>
            </label>
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setIsDragging(true);
              }}
              onDragLeave={() => setIsDragging(false)}
              onDrop={handleDrop}
              onClick={() => fileInputRef.current?.click()}
              className={`flex flex-col items-center justify-center gap-2 rounded-[var(--radius-card)] border-2 border-dashed px-6 py-10 cursor-pointer transition-colors ${
                isDragging
                  ? "border-[var(--color-navy-700)] bg-[var(--color-navy-50)]"
                  : "border-[var(--color-warmgray-300)] hover:border-[var(--color-navy-600)] hover:bg-[var(--color-navy-50)]"
              }`}
            >
              <input
                ref={fileInputRef}
                type="file"
                accept=".csv"
                className="hidden"
                onChange={(e) => handleFilePick(e.target.files?.[0])}
              />
              {selectedFile ? (
                <>
                  <FileSpreadsheet className="w-8 h-8 text-[var(--color-forest)]" />
                  <span className="text-sm font-medium text-[var(--color-navy-900)]">
                    {selectedFile.name}
                  </span>
                  <span className="text-xs text-[var(--color-warmgray-500)]">
                    {(selectedFile.size / 1024).toFixed(1)} KB — click to change
                  </span>
                </>
              ) : (
                <>
                  <UploadCloud className="w-8 h-8 text-[var(--color-warmgray-500)]" />
                  <span className="text-sm text-[var(--color-warmgray-700)]">
                    Drag and drop your CSV file here, or click to browse
                  </span>
                </>
              )}
            </div>
          </div>

          <div className="flex justify-end">
            <button
              type="submit"
              className="btn btn-primary"
              disabled={upload.isPending}
            >
              {upload.isPending ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : (
                <UploadCloud className="w-4 h-4" />
              )}
              Upload & Process
            </button>
          </div>
        </form>

        {/* ── Result ────────────────────────────────────────────────────── */}
        {upload.data && <UploadResultPanel result={upload.data} />}
      </div>
    </>
  );
}