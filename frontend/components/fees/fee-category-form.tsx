"use client";

import { useState } from "react";
import { Plus, Loader2 } from "lucide-react";
import { Field } from "@/components/ui/field";
import { useCreateFeeCategory } from "@/lib/hooks/use-fees";
import { ApiError } from "@/lib/api/client";

export function FeeCategoryForm({ onCreated }: { onCreated?: () => void }) {
  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  const [isMandatory, setIsMandatory] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const createCategory = useCreateFeeCategory();

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await createCategory.mutateAsync({
        name,
        code,
        is_mandatory: isMandatory,
      });
      setName("");
      setCode("");
      setIsMandatory(true);
      onCreated?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create category");
    }
  }

  return (
    <form onSubmit={handleSubmit} className="card p-5">
      <h3 className="font-display text-base font-600 text-[var(--color-navy-900)] mb-4">
        Add Fee Category
      </h3>

      {error && (
        <div className="mb-4 rounded-[var(--radius-card)] border border-[var(--color-brick)] bg-[var(--color-brick-dim)] px-3 py-2 text-xs text-[var(--color-brick-700)]">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 items-end">
        <Field label="Category name" htmlFor="cat-name" required>
          <input
            id="cat-name"
            className="input-field"
            placeholder="Tuition Fee"
            value={name}
            onChange={(e) => setName(e.target.value)}
            required
            minLength={2}
          />
        </Field>

        <Field label="Code" htmlFor="cat-code" required hint="Short uppercase code">
          <input
            id="cat-code"
            className="input-field uppercase"
            placeholder="TUITION"
            value={code}
            onChange={(e) => setCode(e.target.value.toUpperCase())}
            required
            minLength={2}
          />
        </Field>

        <div className="flex items-center gap-4">
          <label className="flex items-center gap-2 text-sm text-[var(--color-warmgray-700)]">
            <input
              type="checkbox"
              checked={isMandatory}
              onChange={(e) => setIsMandatory(e.target.checked)}
              className="rounded border-[var(--color-warmgray-300)]"
            />
            Mandatory
          </label>
          <button
            type="submit"
            className="btn btn-primary"
            disabled={createCategory.isPending}
          >
            {createCategory.isPending ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : (
              <Plus className="w-4 h-4" />
            )}
            Add
          </button>
        </div>
      </div>
    </form>
  );
}