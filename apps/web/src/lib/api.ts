/**
 * @deprecated Use `@/lib/api-client` with the generated openapi-fetch client instead.
 * This module is retained only for SSE, export downloads, and auth token exchange
 * that are not covered by the OpenAPI schema.
 *
 * Handwritten API client for ArchLens frontend.
 * Design: thin fetch wrapper that:
 * - Attaches Bearer token from in-memory store on every request
 * - Throws ApiError for non-2xx responses with structured data
 * - Supports path params + query string params
 */

export { ApiError } from "@/lib/api-error";
import { ApiError } from "@/lib/api-error";

// Token is fetched from the in-memory store (no localStorage).
import { getToken } from "@/features/auth/tokenStore";

function buildUrl(path: string, params?: Record<string, string>): string {
  const base =
    import.meta.env.VITE_API_BASE_URL ?? window.location.origin;
  const url = new URL(path, base);
  if (params) {
    Object.entries(params).forEach(([k, v]) => url.searchParams.set(k, v));
  }
  return url.toString();
}

async function request<T>(
  method: string,
  path: string,
  options: {
    params?: Record<string, string>;
    body?: unknown;
  } = {},
): Promise<T> {
  const token = getToken();
  const headers: HeadersInit = {
    "Content-Type": "application/json",
    Accept: "application/json",
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const response = await fetch(buildUrl(path, options.params), {
    method,
    headers,
    body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
  });

  if (!response.ok) {
    let detail = response.statusText;
    let body: unknown = null;
    try {
      body = await response.json();
      if (
        body !== null &&
        typeof body === "object" &&
        "detail" in body &&
        typeof (body as Record<string, unknown>).detail === "string"
      ) {
        detail = (body as { detail: string }).detail;
      }
    } catch {
      // Non-JSON error body — use statusText
    }
    throw new ApiError(response.status, detail, body);
  }

  // 204 No Content — return undefined cast to T
  if (response.status === 204) {
    return undefined as T;
  }

  return response.json() as Promise<T>;
}

export const api = {
  get<T>(path: string, params?: Record<string, string>): Promise<T> {
    return request<T>("GET", path, { params });
  },

  post<T>(path: string, body?: unknown): Promise<T> {
    return request<T>("POST", path, { body });
  },

  put<T>(path: string, body?: unknown): Promise<T> {
    return request<T>("PUT", path, { body });
  },

  patch<T>(path: string, body?: unknown): Promise<T> {
    return request<T>("PATCH", path, { body });
  },

  delete<T = void>(path: string): Promise<T> {
    return request<T>("DELETE", path);
  },
};
