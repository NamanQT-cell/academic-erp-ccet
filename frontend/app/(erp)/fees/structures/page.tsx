"use client";

import { useState } from "react";
import { Topbar } from "@/components/layout/topbar";
import { FeeCategoryForm } from "@/components/fees/fee-category-form";
import { FeeStructureForm } from "@/components/fees/fee-structure-form";
import { FeeStructureTable } from "@/components/fees/fee-structure-table";
import { PageLoading } from "@/components/ui/spinner";
import { useFeeCategories, useFeeStructures } from "@/lib/hooks/use-fees";

export default function FeeStructureSetupPage() {
  const [showCategoryForm, setShowCategoryForm] = useState(false);
  const { data: categories, isLoading: loadingCategories } = useFeeCategories();
  const { data: structures, isLoading: loadingStructures } = useFeeStructures();

  return (
    <>
      <Topbar
        title="Fee Structure Setup"
        description="Define fee categories and configure amounts per course and semester"
      />

      <div className="px-8 py-6 max-w-4xl space-y-6">
        {/* ── Categories summary ────────────────────────────────────────── */}
        <section>
          <div className="flex items-center justify-between mb-3">
            <h2 className="font-display text-lg font-600 text-[var(--color-navy-900)]">
              Fee Categories
            </h2>
            <button
              onClick={() => setShowCategoryForm((v) => !v)}
              className="btn btn-secondary !text-xs !py-1.5"
            >
              {showCategoryForm ? "Hide form" : "+ Add category"}
            </button>
          </div>

          {showCategoryForm && (
            <div className="mb-4">
              <FeeCategoryForm onCreated={() => setShowCategoryForm(false)} />
            </div>
          )}

          {loadingCategories ? (
            <PageLoading />
          ) : (
            <div className="flex flex-wrap gap-2">
              {categories?.map((c) => (
                <span
                  key={c.id}
                  className="inline-flex items-center gap-1.5 text-xs font-medium bg-[var(--color-navy-50)] text-[var(--color-navy-800)] px-3 py-1.5 rounded-full border border-[var(--color-navy-100)]"
                >
                  {c.name}
                  <span className="font-mono-id text-[var(--color-warmgray-500)]">
                    {c.code}
                  </span>
                  {!c.is_mandatory && (
                    <span className="text-[var(--color-warmgray-500)]">(optional)</span>
                  )}
                </span>
              ))}
              {categories?.length === 0 && (
                <p className="text-sm text-[var(--color-warmgray-500)]">
                  No categories yet — add one to get started.
                </p>
              )}
            </div>
          )}
        </section>

        {/* ── Structure form ────────────────────────────────────────────── */}
        <section>
          <FeeStructureForm />
        </section>

        {/* ── Existing structures ───────────────────────────────────────── */}
        <section>
          <h2 className="font-display text-lg font-600 text-[var(--color-navy-900)] mb-3">
            Configured Structures
          </h2>
          {loadingStructures ? (
            <PageLoading />
          ) : (
            <FeeStructureTable structures={structures ?? []} />
          )}
        </section>
      </div>
    </>
  );
}