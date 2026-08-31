/**
 * lib/api/client.ts
 * ──────────────────
 * Shared Axios instance for all API calls.
 *
 * Every backend response is wrapped in the standard envelope:
 *   { success, message, data, pagination? }   on success
 *   { success: false, error, detail }          on error
 *
 * The response interceptor unwraps `.data` automatically so calling code
 * works with the actual payload, not the envelope. The error interceptor
 * normalises FastAPI's error shape into a single `ApiError` class so every
 * catch block in the app can rely on the same shape regardless of which
 * endpoint failed.
 */

import axios, { AxiosError, type AxiosInstance } from "axios";
import type { ApiErrorResponse, ApiSuccessResponse } from "@/types/student";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";

export class ApiError extends Error {
  status: number;
  code: string;
  detail: unknown;

  constructor(status: number, code: string, message: string, detail?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.detail = detail;
  }

  /** Field-level validation errors, present when code === "VALIDATION_ERROR" */
  get fieldErrors(): Record<string, string> {
    if (!Array.isArray(this.detail)) return {};
    const out: Record<string, string> = {};
    for (const e of this.detail as { field?: string; msg?: string }[]) {
      if (e.field) {
        // field is like "body.mobile" — strip the "body." prefix
        const key = e.field.replace(/^body\./, "");
        out[key] = e.msg ?? "Invalid value";
      }
    }
    return out;
  }
}

export const apiClient: AxiosInstance = axios.create({
  baseURL: API_BASE_URL,
  timeout: 30_000,
  headers: {
    "Content-Type": "application/json",
  },
});

// ── Response interceptor — unwrap the envelope ──────────────────────────────
apiClient.interceptors.response.use(
  (response) => {
    const body = response.data as ApiSuccessResponse<unknown>;
    // Re-attach pagination so callers can read response.pagination if present
    return { ...response, data: body.data, pagination: body.pagination } as never;
  },
  (error: AxiosError<ApiErrorResponse>) => {
    if (error.response) {
      const body = error.response.data;
      throw new ApiError(
        error.response.status,
        body?.error ?? "UNKNOWN_ERROR",
        typeof body?.detail === "string" ? body.detail : body?.error ?? "Something went wrong",
        body?.detail
      );
    }
    if (error.request) {
      throw new ApiError(0, "NETWORK_ERROR", "Could not reach the server. Check your connection.");
    }
    throw new ApiError(0, "UNKNOWN_ERROR", error.message);
  }
);