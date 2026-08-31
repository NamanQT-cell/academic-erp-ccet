"use client";

/**
 * lib/providers/query-provider.tsx
 * ───────────────────────────────────
 * Wraps the app in a TanStack Query client. Created once per browser
 * session via useState so the QueryClient survives re-renders but is
 * never shared across server requests (important for Next.js App Router).
 */

import { useState, type ReactNode } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

export function QueryProvider({ children }: { children: ReactNode }) {
  const [client] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 30_000,
            refetchOnWindowFocus: false,
            retry: 1,
          },
          mutations: {
            retry: 0,
          },
        },
      })
  );

  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}
