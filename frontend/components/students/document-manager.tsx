"use client";

import { useRef, useState } from "react";
import { Upload, FileCheck2, FileX2, Trash2, BadgeCheck, Loader2 } from "lucide-react";
import {
  useStudentDocuments,
  useUploadDocument,
  useDeleteDocument,
  useVerifyDocument,
} from "@/lib/hooks/use-students";
import { DOCUMENT_TYPE_LABELS, type DocumentType } from "@/types/student";
import { formatDateTime, formatFileSize } from "@/lib/utils/format";
import { ApiError } from "@/lib/api/client";

const DOC_TYPES: DocumentType[] = [
  "aadhaar",
  "tenth_marksheet",
  "twelfth_marksheet",
  "migration_certificate",
  "character_certificate",
  "photograph",
];

export function DocumentManager({ studentId }: { studentId: string }) {
  const { data: documents, isLoading } = useStudentDocuments(studentId);
  const upload = useUploadDocument(studentId);
  const remove = useDeleteDocument(studentId);
  const verify = useVerifyDocument(studentId);

  const [activeUploadType, setActiveUploadType] = useState<DocumentType | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const byType = new Map(documents?.map((d) => [d.doc_type, d]) ?? []);

  function triggerUpload(docType: DocumentType) {
    setActiveUploadType(docType);
    setUploadError(null);
    fileInputRef.current?.click();
  }

  async function handleFileSelected(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file || !activeUploadType) return;

    try {
      await upload.mutateAsync({ file, docType: activeUploadType });
    } catch (err) {
      setUploadError(err instanceof ApiError ? err.message : "Upload failed");
    } finally {
      e.target.value = "";
      setActiveUploadType(null);
    }
  }

  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-12 text-[var(--color-warmgray-500)]">
        <Loader2 className="w-5 h-5 animate-spin mr-2" />
        Loading documents…
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <input
        ref={fileInputRef}
        type="file"
        accept=".pdf,.jpg,.jpeg,.png,.webp"
        className="hidden"
        onChange={handleFileSelected}
      />

      {uploadError && (
        <div className="rounded-[var(--radius-card)] border border-[var(--color-brick)] bg-[var(--color-brick-dim)] px-4 py-3 text-sm text-[var(--color-brick-700)]">
          {uploadError}
        </div>
      )}

      <div className="card divide-y divide-[var(--color-warmgray-200)]">
        {DOC_TYPES.map((docType) => {
          const doc = byType.get(docType);
          const isUploadingThis = upload.isPending && activeUploadType === docType;

          return (
            <div
              key={docType}
              className="flex items-center justify-between gap-4 px-5 py-4"
            >
              <div className="flex items-center gap-3 min-w-0">
                {doc ? (
                  <FileCheck2 className="w-5 h-5 text-[var(--color-forest)] shrink-0" />
                ) : (
                  <FileX2 className="w-5 h-5 text-[var(--color-warmgray-300)] shrink-0" />
                )}
                <div className="min-w-0">
                  <div className="text-sm font-medium text-[var(--color-navy-900)]">
                    {DOCUMENT_TYPE_LABELS[docType]}
                  </div>
                  {doc ? (
                    <div className="text-xs text-[var(--color-warmgray-500)] truncate">
                      {doc.original_name} · {formatFileSize(doc.file_size_kb)} · uploaded{" "}
                      {formatDateTime(doc.uploaded_at)}
                    </div>
                  ) : (
                    <div className="text-xs text-[var(--color-warmgray-500)]">
                      Not uploaded yet
                    </div>
                  )}
                </div>
              </div>

              <div className="flex items-center gap-2 shrink-0">
                {doc?.is_verified && (
                  <span className="badge badge-active">
                    <BadgeCheck className="w-3 h-3" />
                    Verified
                  </span>
                )}

                {doc && !doc.is_verified && (
                  <button
                    onClick={() =>
                      verify.mutate({ docId: doc.id, verifiedBy: "admin" })
                    }
                    className="btn btn-secondary !py-1.5 !px-2.5 !text-xs"
                    disabled={verify.isPending}
                  >
                    Verify
                  </button>
                )}

                {doc && !doc.is_verified && (
                  <button
                    onClick={() => remove.mutate(doc.id)}
                    className="btn btn-danger !py-1.5 !px-2.5"
                    disabled={remove.isPending}
                    aria-label="Delete document"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                )}

                {!doc && (
                  <button
                    onClick={() => triggerUpload(docType)}
                    className="btn btn-secondary !py-1.5 !px-2.5 !text-xs"
                    disabled={upload.isPending}
                  >
                    {isUploadingThis ? (
                      <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    ) : (
                      <Upload className="w-3.5 h-3.5" />
                    )}
                    Upload
                  </button>
                )}
              </div>
            </div>
          );
        })}
      </div>

      <p className="text-xs text-[var(--color-warmgray-500)]">
        Accepted formats: PDF, JPEG, PNG, WEBP — maximum 5 MB per file. Verified
        documents cannot be deleted.
      </p>
    </div>
  );
}
