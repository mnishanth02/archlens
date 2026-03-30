# Phase 2 — Stream B: Scan Management + Progress Table + SSE Client

**Status**: Plan  
**Depends on**: Phase 1 complete (backend scan API endpoints live), Phase 2 Stream A (settings page) not required but recommended  
**Files created**: `src/lib/sse.ts`, `src/hooks/useSSE.ts`, `src/features/scans/queries.ts`, `src/features/scans/mutations.ts`, `src/features/scans/hooks.ts`, `src/components/scans/ScanTable.tsx`, `src/components/scans/ScanStatusBadge.tsx`, `src/components/scans/CreateScanDialog.tsx`, `src/components/scans/ScanDetailSheet.tsx`, `src/components/scans/RepoStatusTable.tsx`, `src/components/scans/ScanProgressBar.tsx`, `src/components/scans/RetryButton.tsx`, `src/test/scans.test.tsx`, `src/test/sse.test.ts`  
**Files modified**: `src/pages/scans/ScansPage.tsx`  
**Migration required**: no

---

## 1. Overview

Stream B delivers the full scan management experience in the browser: a paginated table of scan summaries with filtering, a dialog to create new scans with project or repo selection, a side sheet to drill into a running or completed scan, and a real-time SSE client that pushes live progress directly into the TanStack Query cache without polling.

The SSE layer is the central cross-cutting concern of this stream. Native `EventSource` cannot send `Authorization` headers, so the client is built on the Fetch API with a `ReadableStream` reader. A React hook wraps the low-level client and writes cache updates directly via `queryClient.setQueryData`, keeping all components reactive to live progress with zero extra network requests.

### Component architecture

```
ScansPage
  ├── CreateScanDialog        ← triggers POST /scans
  └── ScanTable               ← paginated, filterable
        └── (row click)
              └── ScanDetailSheet
                    ├── ScanProgressBar
                    ├── RepoStatusTable
                    │     └── ScanStatusBadge (per-repo)
                    └── RetryButton        ← triggers POST /scans/{id}/retry

useSSE (hook)
  └── createScanSSE (lib/sse.ts)
        └── fetch + ReadableStream reader
              └── queryClient.setQueryData updates on each event
```

---

## 2. Prerequisites

- Phase 1 backend scan API is deployed and accessible:
  - `POST /api/v1/scans`
  - `GET /api/v1/scans`
  - `GET /api/v1/scans/{scan_id}`
  - `GET /api/v1/scans/{scan_id}/repos`
  - `POST /api/v1/scans/{scan_id}/retry`
  - `GET /api/v1/scans/{scan_id}/events` (SSE)
  - `GET /api/v1/bitbucket/projects`
  - `GET /api/v1/bitbucket/projects/{project_key}/repos`
- `src/lib/api.ts` exposes `api.get<T>()`, `api.post<T>()`, `ApiError`
- `src/types/index.ts` contains all shared types (see §4 for exact shapes)
- `src/lib/queryClient.ts` provides a configured `QueryClient` (staleTime 30s, gcTime 5min, retry 1)
- Auth token is retrievable from the existing token store (used in `api.ts` already)
- shadcn/ui components installed: `Card`, `Table`, `Badge`, `Progress`, `Dialog`, `Form`, `Select`, `Button`, `Tabs`, `Skeleton`, `AlertDialog`, `Sheet`, `ScrollArea`, `Tooltip`
- `sonner` (or equivalent) toast library available via `import { toast } from "sonner"`

---

## 3. File Inventory

```
apps/web/src/
├── lib/
│   └── sse.ts                           ← NEW (low-level fetch-based SSE client)
├── hooks/
│   └── useSSE.ts                        ← NEW (React hook wrapping SSE)
├── features/
│   └── scans/
│       ├── queries.ts                   ← NEW (TanStack Query option factories)
│       ├── mutations.ts                 ← NEW (useCreateScan, useRetryScan)
│       └── hooks.ts                     ← NEW (convenience hooks)
├── components/
│   └── scans/
│       ├── ScanTable.tsx                ← NEW
│       ├── ScanStatusBadge.tsx          ← NEW
│       ├── CreateScanDialog.tsx         ← NEW
│       ├── ScanDetailSheet.tsx          ← NEW
│       ├── RepoStatusTable.tsx          ← NEW
│       ├── ScanProgressBar.tsx          ← NEW
│       └── RetryButton.tsx              ← NEW
├── pages/
│   └── scans/
│       └── ScansPage.tsx                ← MODIFIED (replace placeholder)
└── test/
    ├── scans.test.tsx                   ← NEW
    └── sse.test.ts                      ← NEW
```

---

## 4. Type Definitions

All types live in `src/types/index.ts`. The following shapes are consumed by this stream — do not redefine them locally; import from `@/types`.

```typescript
// src/types/index.ts  (pre-existing — shown here for reference)

export type ScanStatus = "queued" | "running" | "succeeded" | "failed" | "partial";
export type TriggerType = "manual" | "scheduled" | "retry";

export interface ScanSummary {
  id: string;
  name: string | null;
  status: ScanStatus;
  trigger_type: TriggerType;
  total_repos: number;
  scanned: number;
  failed: number;
  created_at: string;
  updated_at: string;
}

export interface ScanDetail extends ScanSummary {
  parameters: Record<string, unknown>;
  error_log: Array<{ repo_slug: string; message: string }>;
}

export interface ScanCreateRequest {
  name?: string;
  project_keys?: string[];
  repos?: Array<{ project_key: string; slug: string }>;
  branch?: string;
  options?: { include_ai_summary?: boolean; max_parallel_repos?: number };
}

export interface RetryRequest {
  mode: "failed_only";
}

export interface ScanRepoStatusItem {
  id: string;
  repo_id: string;
  project_key: string;
  repo_slug: string;
  repo_name: string;
  branch: string | null;
  status: string;
  warnings: string[];
  retries: number;
  started_at: string | null;
  completed_at: string | null;
  error_msg: string | null;
}

export interface Paginated<T> {
  items: T[];
  page: number;
  page_size: number;
  total: number;
}

export type SSEEventType =
  | "scan.updated"
  | "scan.completed"
  | "scan.failed"
  | "repo.updated"
  | "heartbeat";

export interface SSEScanEvent {
  scan_id: string;
  status: ScanStatus;
  total_repos: number;
  scanned: number;
  failed: number;
  updated_at: string;
}

export interface SSERepoEvent extends SSEScanEvent {
  repo_id: string;
  repo_slug: string;
}

export interface BitbucketProject {
  id: string;
  key: string;
  name: string;
  description?: string;
}

export interface BitbucketRepo {
  id: string;
  key: string;
  slug: string;
  name: string;
  description?: string;
  default_branch?: string;
}
```

---

## 5. File Specifications

### 5.1 `src/lib/sse.ts`

Low-level SSE client over fetch. Native `EventSource` does not support custom headers, so Bearer token authentication requires a manual implementation using `fetch` with `ReadableStream`.

#### Full implementation

```typescript
import type { SSEScanEvent, SSERepoEvent } from "@/types";

const BASE_BACKOFF_MS = 1_000;
const MAX_BACKOFF_MS = 30_000;
const MAX_RETRIES_BEFORE_DEGRADED = 3;

export interface ScanSSEHandlers {
  onScanUpdate: (data: SSEScanEvent) => void;
  onRepoUpdate: (data: SSERepoEvent) => void;
  onComplete: (data: SSEScanEvent) => void;
  onFailed: (data: SSEScanEvent) => void;
  onError: (error: Error, retryCount: number) => void;
}

/**
 * Connects to the scan SSE endpoint using fetch + ReadableStream.
 * Handles reconnection with exponential backoff.
 * Returns a cleanup function — call it to permanently stop the connection.
 */
export function createScanSSE(
  scanId: string,
  token: string,
  handlers: ScanSSEHandlers,
  baseUrl = "",
): () => void {
  let cancelled = false;
  let retryCount = 0;
  let retryTimeout: ReturnType<typeof setTimeout> | null = null;
  let abortController: AbortController | null = null;

  async function connect(): Promise<void> {
    if (cancelled) return;

    abortController = new AbortController();

    try {
      const response = await fetch(`${baseUrl}/api/v1/scans/${scanId}/events`, {
        headers: {
          Authorization: `Bearer ${token}`,
          Accept: "text/event-stream",
          "Cache-Control": "no-cache",
        },
        signal: abortController.signal,
      });

      if (!response.ok) {
        throw new Error(`SSE connection failed: HTTP ${response.status}`);
      }

      if (!response.body) {
        throw new Error("SSE response body is null");
      }

      // Reset retry state on successful connection
      retryCount = 0;
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (!cancelled) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const frames = buffer.split("\n\n");
        // Last element may be a partial frame — keep it in the buffer
        buffer = frames.pop() ?? "";

        for (const frame of frames) {
          if (!frame.trim()) continue;
          parseAndDispatch(frame, handlers);
        }
      }
    } catch (err) {
      if (cancelled) return;
      retryCount += 1;
      handlers.onError(err instanceof Error ? err : new Error(String(err)), retryCount);
      scheduleReconnect();
    }
  }

  function scheduleReconnect(): void {
    if (cancelled) return;
    const backoff = Math.min(BASE_BACKOFF_MS * 2 ** (retryCount - 1), MAX_BACKOFF_MS);
    retryTimeout = setTimeout(() => {
      if (!cancelled) connect();
    }, backoff);
  }

  connect();

  return function cleanup(): void {
    cancelled = true;
    if (retryTimeout !== null) {
      clearTimeout(retryTimeout);
    }
    abortController?.abort();
  };
}

// ─── SSE frame parser ────────────────────────────────────────────────────────

function parseAndDispatch(frame: string, handlers: ScanSSEHandlers): void {
  const lines = frame.split("\n");
  let eventType = "";
  let dataLine = "";

  for (const line of lines) {
    if (line.startsWith("event:")) {
      eventType = line.slice("event:".length).trim();
    } else if (line.startsWith("data:")) {
      dataLine = line.slice("data:".length).trim();
    }
    // Comment lines (heartbeat ": heartbeat") — silently ignored
  }

  if (!eventType || !dataLine) return;

  let data: unknown;
  try {
    data = JSON.parse(dataLine);
  } catch {
    return; // malformed JSON — skip frame
  }

  switch (eventType) {
    case "scan.updated":
      handlers.onScanUpdate(data as SSEScanEvent);
      break;
    case "scan.completed":
      handlers.onComplete(data as SSEScanEvent);
      break;
    case "scan.failed":
      handlers.onFailed(data as SSEScanEvent);
      break;
    case "repo.updated":
      handlers.onRepoUpdate(data as SSERepoEvent);
      break;
    case "heartbeat":
      // Reset is implicit — retryCount is already 0 when connected
      break;
    default:
      break;
  }
}

export { MAX_RETRIES_BEFORE_DEGRADED };
```

**Key decisions**:
- `cancelled` flag is checked before every reconnect to prevent a race where cleanup is called while a reconnect timer is pending.
- `buffer` accumulates incomplete frames across `read()` calls; only complete frames delimited by `\n\n` are dispatched.
- Heartbeat comment lines (`: heartbeat`) have no `event:` line and no `data:` line — they are silently dropped by the parser's guard on `!eventType || !dataLine`.

---

### 5.2 `src/hooks/useSSE.ts`

React hook that wraps `createScanSSE`, injects the auth token, and writes live data into the TanStack Query cache.

```typescript
import { useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";

import { createScanSSE, MAX_RETRIES_BEFORE_DEGRADED } from "@/lib/sse";
import { scanKeys } from "@/features/scans/queries";
import { getToken } from "@/lib/auth";   // existing token accessor — adjust import if needed
import type { Paginated, ScanDetail, ScanRepoStatusItem, SSEScanEvent, SSERepoEvent } from "@/types";

interface UseSSEResult {
  connected: boolean;
  degraded: boolean;   // true after MAX_RETRIES_BEFORE_DEGRADED failures
  error: string | null;
}

/**
 * Subscribe to live scan progress updates for a given scanId.
 * Pass null to disable (e.g., for completed scans or when detail sheet is closed).
 * Cache updates are written directly via queryClient.setQueryData.
 */
export function useSSE(scanId: string | null): UseSSEResult {
  const queryClient = useQueryClient();
  const [connected, setConnected] = useState(false);
  const [degraded, setDegraded] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const cleanupRef = useRef<(() => void) | null>(null);

  useEffect(() => {
    if (!scanId) return;

    const token = getToken();
    if (!token) return;

    setConnected(false);
    setDegraded(false);
    setError(null);

    const cleanup = createScanSSE(scanId, token, {
      onScanUpdate(data: SSEScanEvent) {
        setConnected(true);
        applyScanEventToCache(queryClient, data);
      },
      onComplete(data: SSEScanEvent) {
        setConnected(true);
        applyScanEventToCache(queryClient, data);
        // Terminal event — mark as disconnected after writing
        setConnected(false);
      },
      onFailed(data: SSEScanEvent) {
        setConnected(true);
        applyScanEventToCache(queryClient, data);
        setConnected(false);
      },
      onRepoUpdate(data: SSERepoEvent) {
        setConnected(true);
        applyRepoEventToCache(queryClient, scanId, data);
      },
      onError(err: Error, retryCount: number) {
        setConnected(false);
        setError(err.message);
        if (retryCount >= MAX_RETRIES_BEFORE_DEGRADED) {
          setDegraded(true);
        }
      },
    });

    cleanupRef.current = cleanup;

    return () => {
      cleanup();
      cleanupRef.current = null;
    };
  }, [scanId, queryClient]);

  return { connected, degraded, error };
}

// ─── Cache updaters ───────────────────────────────────────────────────────────

function applyScanEventToCache(
  queryClient: ReturnType<typeof useQueryClient>,
  data: SSEScanEvent,
): void {
  // Update the detail cache
  queryClient.setQueryData<ScanDetail>(
    scanKeys.detail(data.scan_id),
    (prev) => {
      if (!prev) return prev;
      return {
        ...prev,
        status: data.status,
        total_repos: data.total_repos,
        scanned: data.scanned,
        failed: data.failed,
        updated_at: data.updated_at,
      };
    },
  );

  // Update matching entry in all list caches
  queryClient.setQueriesData<Paginated<ScanDetail>>(
    { queryKey: scanKeys.lists() },
    (prev) => {
      if (!prev) return prev;
      return {
        ...prev,
        items: prev.items.map((item) =>
          item.id === data.scan_id
            ? { ...item, status: data.status, scanned: data.scanned, failed: data.failed, updated_at: data.updated_at }
            : item,
        ),
      };
    },
  );
}

function applyRepoEventToCache(
  queryClient: ReturnType<typeof useQueryClient>,
  scanId: string,
  data: SSERepoEvent,
): void {
  queryClient.setQueryData<Paginated<ScanRepoStatusItem>>(
    scanKeys.repos(scanId),
    (prev) => {
      if (!prev) return prev;
      return {
        ...prev,
        items: prev.items.map((item) =>
          item.repo_id === data.repo_id ? { ...item, status: data.status } : item,
        ),
      };
    },
  );
}
```

**Design notes**:
- `setQueriesData` (plural) is used for list caches so all active filter combinations are updated simultaneously.
- Functional updaters (`(prev) => ...`) are mandatory — they avoid stale closure problems when multiple SSE events arrive within the same render cycle.
- `getToken()` must be the same accessor used by `api.ts`. If the project uses a Zustand auth store, import accordingly (e.g., `useAuthStore.getState().token`).

---

### 5.3 `src/features/scans/queries.ts`

Query key factory and query option factories consumed by hooks and components.

```typescript
import { queryOptions } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { Paginated, ScanDetail, ScanRepoStatusItem, ScanSummary, BitbucketProject, BitbucketRepo } from "@/types";

// ─── Query key factory ────────────────────────────────────────────────────────

export const scanKeys = {
  all: ["scans"] as const,
  lists: () => [...scanKeys.all, "list"] as const,
  list: (filters: Record<string, unknown>) => [...scanKeys.all, "list", filters] as const,
  details: () => [...scanKeys.all, "detail"] as const,
  detail: (id: string) => [...scanKeys.all, "detail", id] as const,
  repos: (id: string) => [...scanKeys.all, "detail", id, "repos"] as const,
};

export const bitbucketKeys = {
  projects: () => ["bitbucket", "projects"] as const,
  repos: (projectKey: string) => ["bitbucket", "projects", projectKey, "repos"] as const,
};

// ─── Scan list ────────────────────────────────────────────────────────────────

export interface ScanListFilters {
  page?: number;
  page_size?: number;
  status?: string;
}

export function scanListQueryOptions(filters: ScanListFilters = {}) {
  const { page = 1, page_size = 25, status } = filters;
  const params: Record<string, unknown> = { page, page_size };
  if (status) params.status = status;

  return queryOptions({
    queryKey: scanKeys.list(params),
    queryFn: () => api.get<Paginated<ScanSummary>>("/api/v1/scans", params),
  });
}

// ─── Scan detail ──────────────────────────────────────────────────────────────

export function scanDetailQueryOptions(scanId: string) {
  return queryOptions({
    queryKey: scanKeys.detail(scanId),
    queryFn: () => api.get<ScanDetail>(`/api/v1/scans/${scanId}`),
    enabled: Boolean(scanId),
  });
}

// ─── Scan repo statuses ───────────────────────────────────────────────────────

export interface RepoStatusFilters {
  page?: number;
  page_size?: number;
  status?: string;
}

export function scanRepoStatusQueryOptions(scanId: string, filters: RepoStatusFilters = {}) {
  const { page = 1, page_size = 25, status } = filters;
  const params: Record<string, unknown> = { page, page_size };
  if (status) params.status = status;

  return queryOptions({
    queryKey: [...scanKeys.repos(scanId), params],
    queryFn: () => api.get<Paginated<ScanRepoStatusItem>>(`/api/v1/scans/${scanId}/repos`, params),
    enabled: Boolean(scanId),
  });
}

// ─── Bitbucket catalog ────────────────────────────────────────────────────────

export function bitbucketProjectsQueryOptions(page = 1, page_size = 25) {
  return queryOptions({
    queryKey: [...bitbucketKeys.projects(), { page, page_size }],
    queryFn: () => api.get<Paginated<BitbucketProject>>("/api/v1/bitbucket/projects", { page, page_size }),
    staleTime: 5 * 60 * 1_000, // projects don't change often
  });
}

export function bitbucketReposQueryOptions(projectKey: string, page = 1, page_size = 50) {
  return queryOptions({
    queryKey: [...bitbucketKeys.repos(projectKey), { page, page_size }],
    queryFn: () =>
      api.get<Paginated<BitbucketRepo>>(
        `/api/v1/bitbucket/projects/${projectKey}/repos`,
        { page, page_size },
      ),
    enabled: Boolean(projectKey),
    staleTime: 5 * 60 * 1_000,
  });
}
```

---

### 5.4 `src/features/scans/mutations.ts`

TanStack Query mutations for creating and retrying scans.

```typescript
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { api, ApiError } from "@/lib/api";
import { scanKeys } from "./queries";
import type { ScanCreateRequest, ScanSummary, RetryRequest } from "@/types";

// ─── useCreateScan ─────────────────────────────────────────────────────────────

export function useCreateScan() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: ScanCreateRequest) =>
      api.post<ScanSummary>("/api/v1/scans", payload),
    onSuccess: (newScan) => {
      queryClient.invalidateQueries({ queryKey: scanKeys.lists() });
      toast.success("Scan created", {
        description: newScan.name ?? `Scan ${newScan.id.slice(0, 8)}`,
      });
    },
    onError: (err: unknown) => {
      if (err instanceof ApiError) {
        if (err.status === 503) {
          toast.error("Bitbucket not configured", {
            description: "Configure Bitbucket credentials in Settings before creating a scan.",
          });
          return;
        }
        if (err.status === 422) {
          toast.error("No repositories resolved", {
            description:
              typeof err.body?.detail === "string"
                ? err.body.detail
                : "The selected projects/repos resolved to zero repositories.",
          });
          return;
        }
      }
      toast.error("Failed to create scan", {
        description: err instanceof Error ? err.message : "Unknown error",
      });
    },
  });
}

// ─── useRetryScan ──────────────────────────────────────────────────────────────

export function useRetryScan(scanId: string) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: RetryRequest) =>
      api.post<ScanSummary>(`/api/v1/scans/${scanId}/retry`, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: scanKeys.detail(scanId) });
      queryClient.invalidateQueries({ queryKey: scanKeys.repos(scanId) });
      queryClient.invalidateQueries({ queryKey: scanKeys.lists() });
      toast.success("Retry queued", {
        description: "Failed repositories have been requeued.",
      });
    },
    onError: (err: unknown) => {
      if (err instanceof ApiError) {
        if (err.status === 409) {
          toast.error("Scan is still running", {
            description: "Cannot retry while the scan is in progress.",
          });
          return;
        }
        if (err.status === 422) {
          toast.error("Nothing to retry", {
            description: "No failed repositories are eligible for retry.",
          });
          return;
        }
      }
      toast.error("Retry failed", {
        description: err instanceof Error ? err.message : "Unknown error",
      });
    },
  });
}
```

---

### 5.5 `src/features/scans/hooks.ts`

Thin convenience hooks that compose queries and mutations for use in components.

```typescript
import { useQuery } from "@tanstack/react-query";
import { scanListQueryOptions, scanDetailQueryOptions, scanRepoStatusQueryOptions, type ScanListFilters, type RepoStatusFilters } from "./queries";
import { useCreateScan, useRetryScan } from "./mutations";

export { useCreateScan, useRetryScan };

export function useScanList(filters: ScanListFilters = {}) {
  return useQuery(scanListQueryOptions(filters));
}

export function useScanDetail(scanId: string) {
  return useQuery(scanDetailQueryOptions(scanId));
}

export function useScanRepos(scanId: string, filters: RepoStatusFilters = {}) {
  return useQuery(scanRepoStatusQueryOptions(scanId, filters));
}
```

---

### 5.6 `src/components/scans/ScanStatusBadge.tsx`

Color-coded badge for scan and repo statuses.

```typescript
import { Badge } from "@/components/ui/badge";
import type { ScanStatus } from "@/types";

const STATUS_CONFIG: Record<string, { label: string; variant: "default" | "secondary" | "destructive" | "outline"; className: string }> = {
  queued:    { label: "Queued",    variant: "secondary", className: "bg-gray-100 text-gray-700 border-gray-300" },
  running:   { label: "Running",   variant: "default",   className: "bg-blue-100 text-blue-700 border-blue-300 animate-pulse" },
  succeeded: { label: "Succeeded", variant: "default",   className: "bg-green-100 text-green-700 border-green-300" },
  failed:    { label: "Failed",    variant: "destructive", className: "bg-red-100 text-red-700 border-red-300" },
  partial:   { label: "Partial",   variant: "outline",   className: "bg-yellow-100 text-yellow-700 border-yellow-300" },
};

interface Props {
  status: string;
}

export function ScanStatusBadge({ status }: Props) {
  const config = STATUS_CONFIG[status] ?? {
    label: status,
    variant: "secondary" as const,
    className: "",
  };
  return (
    <Badge variant={config.variant} className={config.className}>
      {config.label}
    </Badge>
  );
}
```

---

### 5.7 `src/components/scans/ScanProgressBar.tsx`

Stacked progress bar showing succeeded (green) and failed (red) counts relative to total.

```typescript
import { cn } from "@/lib/utils";

interface Props {
  scanned: number;
  failed: number;
  total: number;
  className?: string;
}

export function ScanProgressBar({ scanned, failed, total, className }: Props) {
  const safeTotal = Math.max(total, 1);
  const succeededPct = Math.min((scanned / safeTotal) * 100, 100);
  const failedPct = Math.min((failed / safeTotal) * 100, 100 - succeededPct);

  return (
    <div className={cn("space-y-1", className)}>
      <div className="relative h-2 w-full overflow-hidden rounded-full bg-gray-200">
        <div
          className="absolute left-0 top-0 h-full bg-green-500 transition-[width] duration-500 ease-in-out"
          style={{ width: `${succeededPct}%` }}
        />
        <div
          className="absolute top-0 h-full bg-red-500 transition-[width] duration-500 ease-in-out"
          style={{ left: `${succeededPct}%`, width: `${failedPct}%` }}
        />
      </div>
      <p className="text-xs text-muted-foreground">
        {scanned}/{total} repos
        {failed > 0 && (
          <span className="ml-1 text-red-600">({failed} failed)</span>
        )}
      </p>
    </div>
  );
}
```

---

### 5.8 `src/components/scans/ScanTable.tsx`

Paginated, filterable table of scan summaries.

#### Imports

```typescript
import { useState } from "react";
import { formatDistanceToNow } from "date-fns";

import {
  Table, TableBody, TableCell, TableHead, TableHeader, TableRow,
} from "@/components/ui/table";
import { Button } from "@/components/ui/button";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";

import { ScanStatusBadge } from "./ScanStatusBadge";
import { useScanList } from "@/features/scans/hooks";
import type { ScanSummary } from "@/types";
```

#### Component structure

```typescript
const STATUS_OPTIONS = [
  { value: "",          label: "All statuses" },
  { value: "queued",    label: "Queued" },
  { value: "running",   label: "Running" },
  { value: "succeeded", label: "Succeeded" },
  { value: "failed",    label: "Failed" },
  { value: "partial",   label: "Partial" },
];

interface Props {
  onRowClick: (scan: ScanSummary) => void;
}

export function ScanTable({ onRowClick }: Props) {
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState("");

  const { data, isLoading, isError } = useScanList({
    page,
    page_size: 25,
    status: status || undefined,
  });

  const totalPages = data ? Math.ceil(data.total / data.page_size) : 1;

  // ... (see §9 for implementation order)
}
```

**Table columns**:

| Column | Content |
|---|---|
| Name | `scan.name ?? scan.id.slice(0, 8)` (monospace for ID fallback) |
| Status | `<ScanStatusBadge status={scan.status} />` |
| Progress | `{scan.scanned}/{scan.total_repos}` + `<ScanProgressBar />` |
| Trigger | Capitalised `scan.trigger_type` |
| Created | `formatDistanceToNow(new Date(scan.created_at), { addSuffix: true })` |

**Skeleton loading**: render 5 `<TableRow>` with `<Skeleton className="h-4 w-full" />` in each cell while `isLoading`.

**Empty state**: a centred message "No scans yet. Create your first scan." with a `<Button>` to open the create dialog when `data?.items.length === 0`.

**Error state**: brief inline error message with a retry button calling `refetch()`.

---

### 5.9 `src/components/scans/CreateScanDialog.tsx`

Multi-step dialog for creating a new scan.

#### Imports

```typescript
import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useQuery } from "@tanstack/react-query";

import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter,
} from "@/components/ui/dialog";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Form, FormField, FormItem, FormLabel, FormControl, FormMessage } from "@/components/ui/form";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Slider } from "@/components/ui/slider";
import { Skeleton } from "@/components/ui/skeleton";

import { bitbucketProjectsQueryOptions, bitbucketReposQueryOptions } from "@/features/scans/queries";
import { useCreateScan } from "@/features/scans/hooks";
```

#### Zod schema

```typescript
const createScanSchema = z
  .object({
    name: z.string().max(255).optional(),
    selectionMode: z.enum(["project", "repo"]),
    selectedProjectKeys: z.array(z.string()),
    selectedRepos: z.array(z.object({ project_key: z.string(), slug: z.string() })),
    branch: z.string().optional(),
    maxParallelRepos: z.number().int().min(1).max(16).default(4),
  })
  .refine(
    (data) => data.selectedProjectKeys.length > 0 || data.selectedRepos.length > 0,
    {
      message: "Select at least one project or repository.",
      path: ["selectedProjectKeys"],
    },
  );

type CreateScanFormValues = z.infer<typeof createScanSchema>;
```

#### Component structure

```typescript
interface Props {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function CreateScanDialog({ open, onOpenChange }: Props) {
  const [activeTab, setActiveTab] = useState<"project" | "repo">("project");
  const [selectedProjectForRepos, setSelectedProjectForRepos] = useState<string>("");

  const form = useForm<CreateScanFormValues>({
    resolver: zodResolver(createScanSchema),
    defaultValues: {
      selectionMode: "project",
      selectedProjectKeys: [],
      selectedRepos: [],
      maxParallelRepos: 4,
    },
  });

  const { data: projectsData, isLoading: projectsLoading } =
    useQuery(bitbucketProjectsQueryOptions());

  const { data: reposData, isLoading: reposLoading } =
    useQuery(bitbucketReposQueryOptions(selectedProjectForRepos));

  const createScan = useCreateScan();

  function onSubmit(values: CreateScanFormValues): void {
    const payload: ScanCreateRequest = {
      name: values.name || undefined,
      project_keys: values.selectionMode === "project" ? values.selectedProjectKeys : [],
      repos: values.selectionMode === "repo" ? values.selectedRepos : [],
      branch: values.branch || undefined,
      options: { include_ai_summary: false, max_parallel_repos: values.maxParallelRepos },
    };
    createScan.mutate(payload, {
      onSuccess: () => onOpenChange(false),
    });
  }

  // ... render
}
```

**Step 1 — Selection tabs**:
- "By Project" tab: checkbox list of projects loaded from `GET /api/v1/bitbucket/projects`. Each checkbox maps to `project.key`. Show `<Skeleton>` rows while loading.
- "By Repository" tab: first a project `<Select>` (triggers `selectedProjectForRepos` state update → enables repo query), then a checkbox list of repos. Each checkbox maps to `{ project_key, slug }`.

**Step 2 — Options** (shown below the tabs, always visible):
- Branch override: plain `<Input>` field, placeholder "Default branch".
- Max parallel repos: `<Slider min={1} max={16} step={1} />` with a numeric label showing current value.

---

### 5.10 `src/components/scans/RepoStatusTable.tsx`

Per-repo status table displayed inside `ScanDetailSheet`.

#### Imports

```typescript
import { useState } from "react";
import { formatDistanceToNow, differenceInSeconds } from "date-fns";

import {
  Table, TableBody, TableCell, TableHead, TableHeader, TableRow,
} from "@/components/ui/table";
import {
  Tooltip, TooltipContent, TooltipProvider, TooltipTrigger,
} from "@/components/ui/tooltip";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

import { ScanStatusBadge } from "./ScanStatusBadge";
import { useScanRepos } from "@/features/scans/hooks";
```

#### Columns

| Column | Content |
|---|---|
| Repo | `repo_name` (`repo_slug` as subtitle in muted text) |
| Branch | `branch ?? "default"` |
| Status | `<ScanStatusBadge status={item.status} />` |
| Retries | Numeric; shown only if `> 0` |
| Duration | `differenceInSeconds(completed_at, started_at)` + "s", or "—" if not complete |
| Warnings | Count `<Badge>` if `> 0`; click to expand tooltip listing each warning |
| Error | Truncated `error_msg`; full text on hover via `<Tooltip>` |

**Pagination**: pass `page` and `page_size=25` to `useScanRepos`; render prev/next controls below table.

---

### 5.11 `src/components/scans/RetryButton.tsx`

Retry button with an `<AlertDialog>` confirmation step.

```typescript
import {
  AlertDialog, AlertDialogAction, AlertDialogCancel,
  AlertDialogContent, AlertDialogDescription,
  AlertDialogFooter, AlertDialogHeader, AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { useRetryScan } from "@/features/scans/hooks";

interface Props {
  scanId: string;
  disabled?: boolean;
}

export function RetryButton({ scanId, disabled }: Props) {
  const retry = useRetryScan(scanId);

  return (
    <AlertDialog>
      <AlertDialogTrigger asChild>
        <Button variant="outline" size="sm" disabled={disabled || retry.isPending}>
          {retry.isPending ? "Retrying…" : "Retry failed repos"}
        </Button>
      </AlertDialogTrigger>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>Retry failed repositories?</AlertDialogTitle>
          <AlertDialogDescription>
            All failed repositories in this scan will be requeued. Repositories that have
            already reached the retry limit (3) will be skipped.
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel>Cancel</AlertDialogCancel>
          <AlertDialogAction onClick={() => retry.mutate({ mode: "failed_only" })}>
            Retry
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
```

**Disabled states**: `disabled` prop is `true` when `scan.status === "running"` (passed from `ScanDetailSheet`).

---

### 5.12 `src/components/scans/ScanDetailSheet.tsx`

Side sheet showing full scan detail, live progress, repo table, and retry action.

#### Imports

```typescript
import { Sheet, SheetContent, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Skeleton } from "@/components/ui/skeleton";
import { Badge } from "@/components/ui/badge";

import { ScanStatusBadge } from "./ScanStatusBadge";
import { ScanProgressBar } from "./ScanProgressBar";
import { RepoStatusTable } from "./RepoStatusTable";
import { RetryButton } from "./RetryButton";
import { useScanDetail } from "@/features/scans/hooks";
import { useSSE } from "@/hooks/useSSE";
```

#### Component structure

```typescript
interface Props {
  scanId: string | null;
  onClose: () => void;
}

export function ScanDetailSheet({ scanId, onClose }: Props) {
  const { data: scan, isLoading } = useScanDetail(scanId ?? "");

  // Connect SSE only while scan is running
  const isRunning = scan?.status === "running" || scan?.status === "queued";
  const { degraded } = useSSE(isRunning ? scanId : null);

  const canRetry =
    scan !== undefined &&
    scan.status !== "running" &&
    scan.status !== "queued" &&
    scan.failed > 0;

  return (
    <Sheet open={scanId !== null} onOpenChange={(open) => !open && onClose()}>
      <SheetContent side="right" className="w-[700px] sm:max-w-[700px]">
        <SheetHeader>
          {isLoading ? (
            <Skeleton className="h-6 w-48" />
          ) : (
            <>
              <SheetTitle className="flex items-center gap-2">
                {scan?.name ?? <span className="font-mono text-sm">{scan?.id.slice(0, 8)}</span>}
                {scan && <ScanStatusBadge status={scan.status} />}
                {degraded && (
                  <Badge variant="outline" className="text-xs text-yellow-600">
                    Live updates degraded
                  </Badge>
                )}
              </SheetTitle>
            </>
          )}
        </SheetHeader>

        <ScrollArea className="mt-4 h-[calc(100vh-8rem)]">
          {scan && (
            <div className="space-y-6 pr-4">
              {/* Progress section */}
              <ScanProgressBar
                scanned={scan.scanned}
                failed={scan.failed}
                total={scan.total_repos}
              />

              {/* Actions */}
              {canRetry && <RetryButton scanId={scan.id} disabled={isRunning} />}

              {/* Repo table */}
              <RepoStatusTable scanId={scan.id} />

              {/* Error log */}
              {scan.error_log?.length > 0 && (
                <section>
                  <h3 className="mb-2 text-sm font-semibold text-destructive">Error log</h3>
                  <ul className="space-y-1 text-xs text-muted-foreground">
                    {scan.error_log.map((entry, i) => (
                      <li key={i} className="rounded border border-red-200 bg-red-50 p-2">
                        <span className="font-mono font-semibold">{entry.repo_slug}</span>:{" "}
                        {entry.message}
                      </li>
                    ))}
                  </ul>
                </section>
              )}
            </div>
          )}
        </ScrollArea>
      </SheetContent>
    </Sheet>
  );
}
```

---

### 5.13 `src/pages/scans/ScansPage.tsx` (modified)

Replace the placeholder implementation entirely:

```typescript
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { CreateScanDialog } from "@/components/scans/CreateScanDialog";
import { ScanDetailSheet } from "@/components/scans/ScanDetailSheet";
import { ScanTable } from "@/components/scans/ScanTable";
import type { ScanSummary } from "@/types";

export function ScansPage() {
  const [createOpen, setCreateOpen] = useState(false);
  const [selectedScan, setSelectedScan] = useState<ScanSummary | null>(null);

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold">Scans</h1>
          <p className="text-muted-foreground">Manage and monitor repository scans.</p>
        </div>
        <Button onClick={() => setCreateOpen(true)}>New scan</Button>
      </div>

      <ScanTable onRowClick={(scan) => setSelectedScan(scan)} />

      <CreateScanDialog open={createOpen} onOpenChange={setCreateOpen} />

      <ScanDetailSheet
        scanId={selectedScan?.id ?? null}
        onClose={() => setSelectedScan(null)}
      />
    </div>
  );
}
```

---

## 6. Implementation Order

Work through files in this sequence to minimise forward dependencies:

```
Step 1  types/index.ts         — verify all type shapes are present (do not modify if already correct)
Step 2  lib/sse.ts             — no React dependencies; testable in isolation
Step 3  features/scans/queries.ts — query keys and option factories; no UI
Step 4  features/scans/mutations.ts — depends on queries (scanKeys)
Step 5  features/scans/hooks.ts   — thin wrappers; depends on queries + mutations
Step 6  hooks/useSSE.ts        — depends on lib/sse.ts + queries.ts (scanKeys)
Step 7  components/scans/ScanStatusBadge.tsx  — pure presentational; no deps
Step 8  components/scans/ScanProgressBar.tsx  — pure presentational; no deps
Step 9  components/scans/ScanTable.tsx        — depends on ScanStatusBadge + hooks
Step 10 components/scans/RepoStatusTable.tsx  — depends on ScanStatusBadge + hooks
Step 11 components/scans/RetryButton.tsx      — depends on mutations
Step 12 components/scans/CreateScanDialog.tsx — depends on mutations + queries (bitbucket)
Step 13 components/scans/ScanDetailSheet.tsx  — composes all scan components + useSSE
Step 14 pages/scans/ScansPage.tsx             — composes table + dialog + sheet
Step 15 test/sse.test.ts       — SSE client unit tests
Step 16 test/scans.test.tsx    — component + integration tests
```

---

## 7. Testing Strategy

Test files live in `src/test/`. Use **Vitest** + **Testing Library** for component tests and Vitest alone for pure logic tests.

### 7.1 `src/test/sse.test.ts` — SSE client unit tests

Mock `globalThis.fetch` with a `ReadableStream` backed by a `TransformStream` controller.

```typescript
// Helper: create a fake SSE response
function makeSSEResponse(controller: ReadableStreamDefaultController<Uint8Array>): Response {
  const stream = new ReadableStream<Uint8Array>({ start: (c) => { controller = c; } });
  return new Response(stream, {
    status: 200,
    headers: { "Content-Type": "text/event-stream" },
  });
}
```

Named test cases:

1. **`dispatches scan.updated event`** — push `event: scan.updated\ndata: {...}\n\n`; assert `onScanUpdate` called with parsed data.
2. **`dispatches repo.updated event`** — push `repo.updated` frame; assert `onRepoUpdate` called.
3. **`dispatches scan.completed event`** — assert `onComplete` called.
4. **`dispatches scan.failed event`** — assert `onFailed` called.
5. **`silently ignores heartbeat comment line`** — push `: heartbeat\n\n`; assert no handler called.
6. **`silently ignores malformed JSON`** — push `event: scan.updated\ndata: {invalid}\n\n`; assert no handler called and no throw.
7. **`buffers partial frames across reads`** — split a single SSE frame across two `read()` calls; assert handler called exactly once.
8. **`reconnects with exponential backoff on network error`** — first `fetch` rejects; assert `onError` called; fake timer advances; second `fetch` is called.
9. **`cleanup cancels pending reconnect timer`** — call cleanup during backoff window; assert no further `fetch` calls.
10. **`cleanup aborts in-flight fetch`** — call cleanup while reading; assert `AbortController.abort()` was called.
11. **`stops reconnecting after cleanup`** — fetch rejects, cleanup called before retry fires; assert fetch called exactly once total.
12. **`handles SSE reconnection`** — simulate first connection drop, verify second connection attempt is made with correct URL and headers.

### 7.2 `src/test/scans.test.tsx` — component tests

Use `renderWithProviders` wrapper (or equivalent in the project's test setup) that wraps with `QueryClientProvider` and `ToastProvider`.

Named test cases:

1. **`renders scan table with data`** — mock `GET /api/v1/scans` → 2 items; assert both scan names appear in the document.
2. **`filters scans by status`** — change status select to "Running"; assert re-fetch called with `status=running` in query params.
3. **`paginates scan list`** — mock total=50, page_size=25; click "Next"; assert page=2 query is issued.
4. **`opens create scan dialog`** — click "New scan" button; assert dialog title is visible.
5. **`creates scan with project selection`** — mock `GET /api/v1/bitbucket/projects`; check a project; submit; assert `POST /api/v1/scans` body contains `project_keys`.
6. **`creates scan with repo selection`** — switch to "By Repository" tab; select project; check a repo; submit; assert body contains `repos`.
7. **`validates at least one selection required`** — submit dialog with no selection; assert validation error message visible; `POST` not called.
8. **`opens scan detail sheet on row click`** — mock `GET /api/v1/scans/{id}`; click a row; assert sheet opens with scan name visible.
9. **`shows live progress via SSE`** — render `ScanDetailSheet` for a running scan; mock `createScanSSE` to immediately call `onScanUpdate`; assert progress bar reflects updated counts.
10. **`retries failed repos`** — render sheet for a failed scan; click "Retry failed repos"; click "Retry" in confirmation dialog; assert `POST /api/v1/scans/{id}/retry` called with `{ mode: "failed_only" }`.
11. **`shows retry disabled when scan running`** — render sheet for a running scan; assert "Retry failed repos" button has `disabled` attribute.
12. **`shows empty state when no scans`** — mock `GET /api/v1/scans` → `{ items: [], total: 0, page: 1, page_size: 25 }`; assert "No scans yet" message visible.
13. **`shows degraded indicator after SSE failures`** — mock `createScanSSE` to call `onError` 3 times; assert "Live updates degraded" badge visible.

### 7.3 Mocking strategy

- Use `msw` (Mock Service Worker) or direct `vi.spyOn(globalThis, "fetch")` for API mocks.
- Mock `createScanSSE` from `@/lib/sse` with `vi.mock` for component tests — do not spin up real fetch streams in component tests.
- Do not mock `queryClient` itself — use a real `QueryClient` with `gcTime: 0` and `retry: false` in tests.

### 7.4 What NOT to test

- TanStack Query internal cache mechanics — trust the library.
- shadcn/ui component internals — assume they work correctly.
- `sonner` toast rendering — assert mutation was called rather than inspecting DOM toasts.
- SSE reconnect timing precision — use `vi.useFakeTimers` and advance time rather than asserting exact millisecond values.

---

## 8. Error Handling

| Scenario | Behaviour |
|---|---|
| `POST /scans` → 503 (Bitbucket not configured) | Toast: "Bitbucket not configured" with link to Settings |
| `POST /scans` → 422 (no repos resolved) | Toast: error detail from response body |
| `POST /scans` → other error | Generic toast: "Failed to create scan" |
| `POST /retry` → 409 (scan running) | Toast: "Cannot retry while scan is running" |
| `POST /retry` → 422 (no failed repos) | Toast: "Nothing to retry" |
| `GET /scans` → network error | Inline error in `ScanTable` with refetch button |
| `GET /scans/{id}` → 404 | `ScanDetailSheet` shows error state: "Scan not found" |
| SSE connection fails (first attempt) | Silent; `onError` callback triggers reconnect backoff |
| SSE fails 3+ consecutive times | `degraded: true` returned from `useSSE`; yellow "Live updates degraded" badge shown in sheet header |
| SSE terminal event received | `useSSE` disconnects automatically; no badge shown |
| Bitbucket projects unavailable in dialog | `<Select>` disabled with placeholder "Could not load projects"; retry button offered |
| Dialog submitted with no Bitbucket projects loaded | Validation error prevents submit; Bitbucket error shown inline |

---

## 9. Gotchas & Pitfalls Register

1. **`EventSource` cannot send `Authorization` headers.**  
   The browser's native `EventSource` API does not support custom request headers. Authentication must be handled via the fetch-based `ReadableStream` approach implemented in `lib/sse.ts`. Never attempt to use `new EventSource(url)` with a token query parameter — it exposes the token in server logs and browser history.

2. **SSE connections must not be duplicated on reconnect.**  
   `createScanSSE` uses a `cancelled` flag to prevent a race where the backoff timer fires after `cleanup()` has already been called. The `AbortController` is per-connection attempt; the flag is per-SSE instance. Both are required.

3. **`setQueryData` must use functional updaters.**  
   Direct object updates in `applyRepoEventToCache` / `applyScanEventToCache` will cause stale closure bugs when multiple SSE events arrive within the same React render cycle. Always use the `(prev) => { ... }` form of `setQueryData`.

4. **`setQueriesData` (plural) for list caches.**  
   A user may have the scan list open with different filters active simultaneously (e.g., "All" and "Running" tabs). Use `queryClient.setQueriesData({ queryKey: scanKeys.lists() })` to update all matching list caches at once, not just the currently-visible one.

5. **SSE `buffer` accumulation across `read()` calls.**  
   A `ReadableStream` `read()` call may return a partial SSE frame if the chunk boundary falls mid-message. The `buffer` variable in `lib/sse.ts` accumulates data and splits only on `\n\n` to ensure complete frames are dispatched. Resetting the buffer per `read()` call would silently drop events.

6. **Heartbeat comment lines have no `event:` field.**  
   The backend sends heartbeats as SSE comment lines (`: heartbeat\n\n`) which have neither an `event:` nor a `data:` field. The parser's guard `if (!eventType || !dataLine) return` handles this correctly — do not add special-case heartbeat parsing logic.

7. **`scan.name` may be `null`.**  
   The backend allows `name` to be null (user omitted it). All UI that displays scan names must fall back to a truncated ID: `scan.name ?? scan.id.slice(0, 8)`. Avoid rendering raw `null` in JSX.

8. **`project_keys` vs `repos` in `ScanCreateRequest`.**  
   When the user selects "By Project", send only `project_keys` (let the backend expand to repos). When the user selects "By Repository", send only `repos` (explicit list). Do not mix both in the same request from the UI — it is valid per the API spec but confusing to debug. The backend deduplicates, but the UI should be explicit.

9. **Bitbucket repo query depends on project selection.**  
   `bitbucketReposQueryOptions` has `enabled: Boolean(projectKey)`. If `projectKey` is an empty string, the query will not fire. Ensure `selectedProjectForRepos` defaults to `""` (falsy) and is only set to a real key when the user makes a project selection in the "By Repository" tab.

10. **`useSSE` must not connect for completed scans.**  
    Pass `scanId = null` to `useSSE` when `scan.status` is `"succeeded"`, `"failed"`, or `"partial"`. The hook short-circuits on `null` and does not create a fetch connection. Connecting to the SSE endpoint for a completed scan causes an immediate terminal event, triggering an unnecessary cache write and reconnect cycle.

11. **`ScanProgressBar` division by zero.**  
    `total_repos` may be `0` on a freshly created scan before the backend has expanded repos. Use `Math.max(total, 1)` as the denominator to avoid `NaN` in percentage calculations.

12. **Pagination defaults: `page_size=25`, backend max is `100`.**  
    The API rejects `page_size > 100` with a 422. Do not allow users or code to request more than 100 items per page. The `scanListQueryOptions` default of 25 is intentional.

13. **Sheet width on small viewports.**  
    `ScanDetailSheet` requests `w-[700px]`. On screens narrower than 700px this will overflow. Add `sm:max-w-[90vw]` or equivalent responsive class so the sheet degrades gracefully on tablets.

14. **`retry.isPending` button label.**  
    While a retry mutation is in flight, the `RetryButton` shows "Retrying…". The `<AlertDialog>` trigger must also be disabled in this state (via `disabled={disabled || retry.isPending}`) so users cannot open the confirmation dialog again while a retry request is pending.
