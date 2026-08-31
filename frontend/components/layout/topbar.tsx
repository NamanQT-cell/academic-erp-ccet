"use client";

import type { ReactNode } from "react";

interface TopbarProps {
  title: string;
  description?: string;
  actions?: ReactNode;
}

export function Topbar({ title, description, actions }: TopbarProps) {
  return (
    <header className="flex items-start justify-between gap-4 px-8 py-6 border-b border-[var(--color-warmgray-200)] bg-[var(--color-paper)]">
      <div>
        <h1 className="font-display text-2xl font-600 text-[var(--color-navy-900)] leading-tight">
          {title}
        </h1>
        {description && (
          <p className="text-sm text-[var(--color-warmgray-500)] mt-1">
            {description}
          </p>
        )}
      </div>
      {actions && <div className="flex items-center gap-2 shrink-0">{actions}</div>}
    </header>
  );
}
