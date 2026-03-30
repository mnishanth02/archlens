# Phase 2 — Overview & Master Plan

> **Phase**: 2 (Frontend Core)
> **Goal**: Fully functional frontend that lets a user configure Bitbucket settings, create and monitor scans, explore the architecture graph, curate edges, and export results
> **Prerequisite**: Phase 1 complete (all exit criteria verified — core backend endpoints working against golden repos, scan and graph contracts stable)
> **Source of truth**: `docs/development-plan.md` §5 (Phase 2), §9 (UI component plan), §10 (Frontend patterns)

---

## 1. What Phase 2 Delivers

Phase 2 fills the Phase 0 frontend scaffold with real UI pages and API integration across four parallel work streams. By the end of Phase 2, a user can configure Bitbucket credentials, trigger scans, watch progress live via SSE, explore the architecture graph with search and filters, curate edges, and export results — all from the browser.

### Deliverables

| # | Deliverable | Stream | Document |
|---|---|---|---|
| 1 | Settings page with masked Bitbucket config + connection test | A | [Settings & Shell](./phase-2-stream-a-settings-shell.md) |
| 2 | App shell polish (sidebar active states, breadcrumb routing, toast integration) | A | [Settings & Shell](./phase-2-stream-a-settings-shell.md) |
| 3 | Shared TypeScript types for all backend contracts | Cross-cutting | This document §7 |
| 4 | Shared hooks and query patterns (usePagination, useSSE, error handling) | Cross-cutting | This document §7 |
| 5 | Scan management page with create dialog (project-wide + repo-specific) | B | [Scan Management](./phase-2-stream-b-scan-management.md) |
| 6 | Scan progress table with live SSE updates | B | [Scan Management](./phase-2-stream-b-scan-management.md) |
| 7 | Scan retry flow for failed repos | B | [Scan Management](./phase-2-stream-b-scan-management.md) |
| 8 | Graph explorer shell with search-first UX | C | [Graph Explorer](./phase-2-stream-c-graph-explorer.md) |
| 9 | Graph canvas (react-force-graph-2d) with filters, legends, expand-on-demand | C | [Graph Explorer](./phase-2-stream-c-graph-explorer.md) |
| 10 | Graph data transform layer (API → force-graph format) | C | [Graph Explorer](./phase-2-stream-c-graph-explorer.md) |
| 11 | Node detail panel (right sheet with neighbors, metadata) | D | [Panels & Export](./phase-2-stream-d-panels-export.md) |
| 12 | Edge detail panel (right sheet with curation confirm/reject) | D | [Panels & Export](./phase-2-stream-d-panels-export.md) |
| 13 | Curation flow (curated_by from auth, optimistic updates) | D | [Panels & Export](./phase-2-stream-d-panels-export.md) |
| 14 | Export modal (CSV/JSON for nodes, edges, subgraph with current filters) | D | [Panels & Export](./phase-2-stream-d-panels-export.md) |
| 15 | shadcn/ui component installation (18 new components) | Cross-cutting | This document §7.1 |

---

## 2. Entry Criteria

Phase 2 may begin only when ALL of these are true:

| # | Criterion | Verification Method |
|---|---|---|
| 1 | Core backend endpoints working against golden repos | `cd apps/api && pytest tests/golden/ -v` — all green |
| 2 | Scan and graph contracts stable enough for UI integration | API response schemas unchanged for ≥1 day; no open schema PRs |
| 3 | Phase 1 exit criteria all verified | Check Phase 1 exit criteria checklist |
| 4 | Frontend scaffold builds and tests pass | `pnpm web:build && pnpm web:test` from repo root |

---

## 3. Exit Criteria

Phase 2 is complete when ALL of these are verified:

| # | Criterion | Verification Method |
|---|---|---|
| 1 | User can save and test Bitbucket settings | Navigate to `/settings`, enter base URL + PAT, save, click "Test Connection", see success/failure toast |
| 2 | User can create project-wide or repo-specific scans | Navigate to `/scans`, click "New Scan", select project or repos, submit — scan appears in table |
| 3 | User can watch scan progress live | Open scan detail, observe repo statuses updating in real time via SSE without page refresh |
| 4 | User can retry failed repos within a scan | Click retry on a failed scan, see failed repos re-queued and progressing |
| 5 | User can explore graph results with search and filters | Navigate to `/graph`, search for a node, see subgraph render on canvas with expand-on-demand |
| 6 | User can inspect node and edge details | Click a node → right panel shows metadata + neighbors; click an edge → right panel shows evidence + curation |
| 7 | User can confirm or reject edges | In edge detail panel, select confirm/reject, see status update with curated_by from auth token |
| 8 | Export works from the UI for current graph filters | Click export, select format (CSV/JSON) and scope, download completes with correct data |
| 9 | Frontend lints, typechecks, and tests pass | `pnpm web:lint && pnpm --filter @archlens/web exec tsc -b --noEmit && pnpm web:test` |
| 10 | No regressions in existing auth flow | Login → protected routes → logout still works end-to-end |

---

## 4. Technology Stack

All core dependencies are already installed in Phase 0. No new npm packages required beyond additional shadcn/ui components (which are copy-pasted, not npm-installed).

### Frontend (already installed)

| Technology | Version | Purpose |
|---|---|---|
| React | 19.2.4 | UI framework |
| React DOM | 19.2.4 | DOM rendering |
| TypeScript | ~6.0.2 | Type safety |
| Vite | 8.0.3 | Build tool & dev server |
| @vitejs/plugin-react | 6.0.1 | React JSX transform |
| Tailwind CSS | 4.2.2 | Utility-first CSS |
| @tailwindcss/vite | 4.2.2 | Vite integration for Tailwind |
| TanStack Query | 5.95.2 | Server state management |
| TanStack Query Devtools | 5.95.2 | Query debugging |
| React Router | 7.13.2 | Client-side routing |
| react-force-graph-2d | 1.29.1 | 2D force-directed graph canvas |
| lucide-react | 1.7.0 | Icon library |
| sonner | 2.0.7 | Toast notifications |
| class-variance-authority | 0.7.1 | Component variant management |
| clsx | 2.1.1 | Conditional class names |
| tailwind-merge | 3.5.0 | Tailwind class deduplication |
| radix-ui | 1.4.3 | Headless UI primitives |

### Dev Dependencies (already installed)

| Technology | Version | Purpose |
|---|---|---|
| Vitest | 4.1.2 | Unit/integration test framework |
| @testing-library/react | 16.3.2 | React component testing |
| @testing-library/user-event | 14.6.1 | User interaction simulation |
| @testing-library/jest-dom | 6.9.1 | DOM assertion matchers |
| jsdom | 29.0.1 | Browser DOM emulation for tests |
| ESLint | 10.1.0 | Linting |
| typescript-eslint | 8.57.2 | TypeScript ESLint rules |
| eslint-plugin-react-hooks | 7.0.1 | React hooks lint rules |
| eslint-plugin-react-refresh | 0.5.2 | HMR boundary lint rules |

---

## 5. Work Streams & Parallel Execution

| Stream | Scope | Dependencies | Key Files |
|---|---|---|---|
| Cross-cutting | Shared types, hooks, shadcn installs, API patterns | None (runs first) | `types/`, `hooks/`, `features/*/queries.ts`, `lib/sse.ts` |
| A: Settings & Shell | Settings page + app shell polish | Cross-cutting types + shared hooks | `pages/settings/`, `features/settings/`, `components/layout/` |
| B: Scan Management | Scan table, create dialog, retry, SSE progress | Cross-cutting types + `useSSE` hook | `pages/scans/`, `features/scans/`, `components/scans/` |
| C: Graph Explorer | Graph canvas, search, filters, legends, expand | Cross-cutting types + graph types | `pages/graph/`, `features/graph/`, `components/graph/`, `lib/graph-transform.ts` |
| D: Panels & Export | Node/edge detail panels, curation, export modal | Cross-cutting types; stream C graph state for panel triggers | `components/panels/`, `features/edges/`, `components/common/ExportModal.tsx` |

### Dependency Graph

```
Cross-cutting (types + hooks + shadcn installs — must be first)
    ├── Stream A (Settings & Shell) ─────────────────────────────────┐
    ├── Stream B (Scan Management + SSE) ────────────────────────────┤
    ├── Stream C (Graph Explorer + Canvas) ──────────────────────────┤
    │       └── Stream D (Panels + Curation + Export) ───────────────┤
    │           depends on C's graph selection state interface        │
    └────────────────────────────────────────────────────────────────→ Integration test
```

**Parallel execution notes:**

- Streams A, B, and C can all start immediately after cross-cutting work and run **truly in parallel**.
- Stream D can start its component scaffolding in parallel, but panel trigger wiring depends on Stream C's graph selection state interface (node/edge click callbacks).
- Stream D does **not** need Stream C fully complete — only the `GraphSelection` type and callback shape.
- All streams share the same cross-cutting types and hooks; changes to shared types must be coordinated.

---

## 6. Plan Documents

| Document | Scope |
|---|---|
| [`phase-2-overview.md`](./phase-2-overview.md) | Master plan, cross-cutting patterns, types, file inventory |
| [`phase-2-stream-a-settings-shell.md`](./phase-2-stream-a-settings-shell.md) | Stream A: Settings page, connection test, shell polish |
| [`phase-2-stream-b-scan-management.md`](./phase-2-stream-b-scan-management.md) | Stream B: Scan CRUD UI, create dialog, progress table, SSE client, retry |
| [`phase-2-stream-c-graph-explorer.md`](./phase-2-stream-c-graph-explorer.md) | Stream C: Graph canvas, search, filters, legends, expand-on-demand |
| [`phase-2-stream-d-panels-export.md`](./phase-2-stream-d-panels-export.md) | Stream D: Node/edge detail panels, curation flow, export modal |

---

## 7. Cross-Cutting Concerns

### 7.1 shadcn/ui Components to Install

The following 18 components must be installed before stream work begins. All use the existing `components.json` config and are placed in `src/components/ui/`.

```bash
# Run from apps/web directory
npx shadcn@latest add table badge progress dialog form select tabs \
  command switch accordion dropdown-menu scroll-area textarea \
  radio-group alert-dialog checkbox alert label slider
```

**Additional runtime dependency** (install once before stream work begins):

```bash
# Run from apps/web directory
npm install date-fns
```

**Already installed** (Phase 0): button, card, input, breadcrumb, separator, sidebar, sheet, skeleton, sonner, tooltip

**Component → View mapping:**

| Component | Used By |
|---|---|
| table, badge, progress, dialog, form, select, tabs, skeleton | Scan Management (Stream B) |
| command, badge, switch, accordion, dropdown-menu, separator, tabs | Graph Explorer (Stream C) |
| sheet, card, badge, tabs, scroll-area | Node Detail Panel (Stream D) |
| sheet, badge, textarea, radio-group, alert-dialog, accordion | Edge Detail Panel (Stream D) |
| dialog, checkbox, select, alert | Export Modal (Stream D) |
| card, form, input, switch, alert, badge, label | Settings Page (Stream A) |

### 7.2 TypeScript Types

Expand the existing stubs in `types/index.ts` into a complete type system. All types mirror the backend Pydantic schemas exactly.

**File: `src/types/index.ts`** — keep existing `ScanStatus` and `NodeType` stubs; update `EdgeType` (change `DEPENDS_ON` → `CONTAINS`); add everything below:

```typescript
// ─── Pagination ──────────────────────────────────────────────────────────────
export interface Paginated<T> {
  items: T[];
  page: number;
  page_size: number;
  total: number;
}

// ─── API Error (matches backend ErrorResponse envelope) ──────────────────────
export interface ErrorDetail {
  code: string;
  message: string;
  details?: Record<string, unknown>;
  request_id?: string;
}

export interface ApiErrorEnvelope {
  error: ErrorDetail;
}

// ─── Auth ────────────────────────────────────────────────────────────────────
// TokenResponse already defined
export interface AuthMeResponse {
  authenticated: boolean;
  subject: string;
}

// ─── Settings ────────────────────────────────────────────────────────────────
export interface BitbucketConfigRead {
  base_url: string;
  username: string;
  verify_ssl: boolean;
  pat_masked: string;
}

export interface BitbucketConfigCreate {
  base_url: string;
  username: string;
  verify_ssl?: boolean;  // default true on backend
  pat: string;
}

export interface BitbucketConfigUpdate {
  base_url: string;
  username: string;
  verify_ssl?: boolean;  // default true on backend
  pat?: string;          // omit to keep existing
}

export interface BitbucketTestRequest {
  base_url: string;
  username: string;
  pat: string;
  verify_ssl?: boolean;  // default true on backend
}

export interface BitbucketTestResponse {
  success: boolean;
  server_version?: string;
  error?: string;
}

// ─── Bitbucket Catalog ───────────────────────────────────────────────────────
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

// ─── Scans ───────────────────────────────────────────────────────────────────
// ScanStatus already defined: "queued" | "running" | "succeeded" | "failed" | "partial"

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
  error_log: Array<Record<string, unknown>>;
}

export interface RepoRef {
  project_key: string;
  slug: string;
}

export interface ScanOptions {
  include_ai_summary?: boolean;  // default false
  max_parallel_repos?: number;   // default 4, range 1–16
}

export interface ScanCreateRequest {
  name?: string;
  project_keys?: string[];
  repos?: RepoRef[];
  branch?: string;
  options?: ScanOptions;
}

export interface RetryRequest {
  mode: "failed_only";
}

export type RepoScanStatus = "queued" | "running" | "succeeded" | "failed";

export interface ScanRepoStatusItem {
  id: string;
  repo_id: string;
  project_key: string;
  repo_slug: string;
  repo_name: string;
  branch: string | null;
  status: RepoScanStatus;
  warnings: string[];
  retries: number;
  started_at: string | null;
  completed_at: string | null;
  error_msg: string | null;
}

// ─── SSE Events ──────────────────────────────────────────────────────────────
export interface ScanEvent {
  event_type: string;
  scan_id: string;
  data: Record<string, unknown>;
}

// ─── Graph ───────────────────────────────────────────────────────────────────
// NodeType already defined: "Repository" | "Service" | "Database" | "Topic" | "ExternalSystem" | "CloudResource"
// NOTE: Update existing EdgeType stub — replace DEPENDS_ON with CONTAINS

export type EdgeType =
  | "CONTAINS"
  | "CALLS"
  | "USES_DB"
  | "PUBLISHES_TO"
  | "CONSUMES_FROM"
  | "USES_CLOUD_RESOURCE";

export type EdgeStatus = "discovered" | "confirmed" | "rejected";

export type Confidence = "high" | "medium" | "low";

export interface EvidenceItem {
  kind: "config" | "code" | "filename" | "manual";
  file?: string;
  locator?: string;
  detail: string;
  source_scan_id?: string;
  confidence: Confidence;
}

export interface NodeOut {
  id: string;
  type: string;
  name: string;
  repo_id: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface NodeAliasOut {
  id: number;
  alias: string;
  normalized_alias: string;
  source: string;
  created_at: string;
}

export interface NodeDetail extends NodeOut {
  aliases: NodeAliasOut[];
}

export interface EdgeOut {
  id: string;
  source_id: string;
  target_id: string;
  type: string;
  confidence: string;
  evidence: Array<Record<string, unknown>>;
  status: string;
  first_seen_scan_id: string | null;
  last_seen_scan_id: string | null;
  curation_note: string | null;
  curated_by: string | null;
  curated_at: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface EdgeDetail extends EdgeOut {
  source_name: string | null;
  target_name: string | null;
}

export interface EdgeCurationRequest {
  status: "discovered" | "confirmed" | "rejected";
  note?: string;
}

export interface SubgraphResponse {
  nodes: NodeOut[];
  edges: EdgeOut[];
}

export interface NeighborResponse {
  root: string;
  nodes: NodeOut[];
  edges: EdgeOut[];
}

// ─── Export ──────────────────────────────────────────────────────────────────
export type ExportFormat = "csv" | "json";
export type ExportScope = "nodes" | "edges" | "graph";
```

> **File organization**: API-mirroring types (everything above) go in `src/types/index.ts`.
> Frontend-only graph visualization types (`GraphNode`, `GraphLink`, `GraphData`,
> `GraphSelection`, `GraphFilterState`) go in `src/types/graph.ts`. All streams must import
> API types from `@/types` and graph types from `@/types/graph`.

### 7.3 Shared Hooks

**`hooks/usePagination.ts`** — manages page/page_size state for any paginated endpoint:

```typescript
interface UsePaginationOptions {
  initialPage?: number;
  initialPageSize?: number;
}
interface PaginationState {
  page: number;
  pageSize: number;
  setPage: (p: number) => void;
  setPageSize: (ps: number) => void;
  toParams: () => Record<string, string>;
}
```

**`lib/sse.ts`** — low-level SSE client wrapping `EventSource` with auth token:

```typescript
// Creates an EventSource for /api/v1/scans/{scanId}/events
// Reconnects on error with exponential backoff (max 30s)
// Calls onEvent(type, data) for each parsed event
// Returns cleanup function
export function createScanSSE(scanId: string, handlers: SSEHandlers): () => void;
```

**`hooks/useSSE.ts`** — React hook wrapping `createScanSSE`:

```typescript
// Connects on mount, disconnects on unmount
// Updates React Query cache directly for real-time updates
// Returns { connected: boolean; degraded: boolean; error: string | null }
export function useSSE(scanId: string | null): SSEState;
```

**`hooks/useDebounce.ts`** — debounced value for search inputs:

```typescript
export function useDebounce<T>(value: T, delayMs?: number): T;
```

### 7.4 Common API Patterns

All streams must follow these patterns:

**Query key convention:**
```typescript
// Feature-scoped query keys for cache management
const scanKeys = {
  all: ["scans"] as const,
  lists: () => [...scanKeys.all, "list"] as const,
  list: (filters: ScanFilters) => [...scanKeys.all, "list", filters] as const,
  details: () => [...scanKeys.all, "detail"] as const,
  detail: (id: string) => [...scanKeys.all, "detail", id] as const,
};
```

**Query function pattern:**
```typescript
// Each feature defines queryOptions in features/<name>/queries.ts
export const scanDetailQuery = (id: string) =>
  queryOptions({
    queryKey: scanKeys.detail(id),
    queryFn: () => api.get<ScanDetail>(`/api/v1/scans/${id}`),
  });
```

**Mutation with invalidation pattern:**
```typescript
export function useCreateScan() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: ScanCreateRequest) =>
      api.post<ScanDetail>("/api/v1/scans", body),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: scanKeys.lists() });
    },
  });
}
```

**Error handling pattern:**
```typescript
// Import ApiError from lib/api.ts
// In mutation onError, show toast:
import { toast } from "sonner";

onError: (error) => {
  const message = error instanceof ApiError ? error.detail : "An unexpected error occurred";
  toast.error(message);
};
```

**Paginated query pattern:**
```typescript
export const scanListQuery = (filters: ScanFilters) =>
  queryOptions({
    queryKey: scanKeys.list(filters),
    queryFn: () =>
      api.get<Paginated<ScanSummary>>("/api/v1/scans", {
        page: String(filters.page),
        page_size: String(filters.pageSize),
        ...(filters.status ? { status: filters.status } : {}),
      }),
    placeholderData: keepPreviousData,
  });
```

### 7.5 Animation Policy

**Non-negotiable**: No framer-motion. All animations use:

- Tailwind `transition-*` classes for simple state changes
- Radix `data-[state=open]` / `data-[state=closed]` for dialog/sheet animations
- CSS `@keyframes` only for loading spinners and pulse effects

Specific guidance per view:

| View | Allowed Animations |
|---|---|
| Scan Management | Progress bar `transition-[width]`, row background `transition-colors` |
| Graph Explorer | Panel slide-ins via `transition-all duration-200` only; **no** decorative graph motion |
| Node Detail Panel | Right sheet slide via Radix `data-state` classes |
| Edge Detail Panel | Small state change emphasis after confirm/reject via `transition-colors` |
| Export Modal | Loading pulse via `animate-pulse` only |
| Settings Page | Inline success/error fades via `transition-opacity` |

---

## 8. File Inventory

### Total files to create: ~55+

### Cross-cutting files (create/modify)

| File | Action | Description |
|---|---|---|
| `src/types/index.ts` | **Modify** | Expand type stubs to full type system (§7.2) |
| `src/lib/sse.ts` | **Create** | Low-level SSE client with reconnection logic |
| `src/lib/graph-transform.ts` | **Create** | API → force-graph data transforms (SubgraphResponse → GraphData) |
| `src/hooks/usePagination.ts` | **Create** | Pagination state management hook |
| `src/hooks/useSSE.ts` | **Create** | React hook wrapping SSE client with query cache integration |
| `src/hooks/useDebounce.ts` | **Create** | Debounced value hook for search inputs |
| `src/components/ui/*.tsx` | **Create** | 18 shadcn/ui component files (via `npx shadcn@latest add`) |

### Stream A: Settings & Shell (~8 files)

| File | Action | Description |
|---|---|---|
| `src/features/settings/queries.ts` | **Create** | Query options + mutations for settings CRUD + test |
| `src/features/settings/hooks.ts` | **Create** | `useSettings`, `useSaveSettings`, `useTestConnection` hooks |
| `src/pages/settings/SettingsPage.tsx` | **Modify** | Replace placeholder with full settings form |
| `src/components/settings/BitbucketConfigForm.tsx` | **Create** | Form with masked PAT, base URL, username inputs |
| `src/components/settings/ConnectionTestButton.tsx` | **Create** | Test button with loading/success/error states |
| `src/components/layout/AppSidebar.tsx` | **Modify** | Active link highlighting, navigation state |
| `src/components/layout/AppBreadcrumb.tsx` | **Modify** | Dynamic breadcrumb from route metadata |
| `src/test/settings.test.tsx` | **Create** | Settings page tests (render, save, test connection) |

### Stream B: Scan Management (~12 files)

| File | Action | Description |
|---|---|---|
| `src/features/scans/queries.ts` | **Create** | Query options for scan list, detail, repo statuses |
| `src/features/scans/mutations.ts` | **Create** | `useCreateScan`, `useRetryScan` mutations |
| `src/features/scans/hooks.ts` | **Create** | `useScanList`, `useScanDetail`, `useScanRepoStatuses` hooks |
| `src/pages/scans/ScansPage.tsx` | **Modify** | Replace placeholder with full scan management UI |
| `src/components/scans/ScanTable.tsx` | **Create** | Paginated table of scan summaries with status badges |
| `src/components/scans/ScanStatusBadge.tsx` | **Create** | Color-coded badge for scan status |
| `src/components/scans/CreateScanDialog.tsx` | **Create** | Dialog with project/repo selection, branch override, options |
| `src/components/scans/ScanDetailSheet.tsx` | **Create** | Sheet showing scan detail + repo status table |
| `src/components/scans/RepoStatusTable.tsx` | **Create** | Table of per-repo scan statuses with warnings |
| `src/components/scans/ScanProgressBar.tsx` | **Create** | Animated progress bar (scanned/total) |
| `src/components/scans/RetryButton.tsx` | **Create** | Retry failed repos button with confirmation |
| `src/test/scans.test.tsx` | **Create** | Scan page tests (list, create, progress, retry) |

### Stream C: Graph Explorer (~12 files)

| File | Action | Description |
|---|---|---|
| `src/features/graph/queries.ts` | **Create** | Query options for subgraph, nodes, neighbors |
| `src/features/graph/hooks.ts` | **Create** | `useSubgraph`, `useNodeSearch`, `useGraphFilters` hooks |
| `src/features/graph/state.ts` | **Create** | Graph selection state, filter state management |
| `src/pages/graph/GraphPage.tsx` | **Modify** | Replace placeholder with graph explorer layout |
| `src/components/graph/GraphCanvas.tsx` | **Create** | react-force-graph-2d wrapper with callbacks |
| `src/components/graph/GraphSearch.tsx` | **Create** | Command-palette style node search |
| `src/components/graph/GraphFilters.tsx` | **Create** | Filter sidebar (node types, edge types, status, confidence) |
| `src/components/graph/GraphLegend.tsx` | **Create** | Color/shape legend for node and edge types |
| `src/components/graph/GraphTooltip.tsx` | **Create** | Custom positioned div for node/link hover tooltip |
| `src/components/graph/GraphToolbar.tsx` | **Create** | Zoom controls, fit-to-view, reset button |
| `src/lib/graph-transform.ts` | **Create** | SubgraphResponse → GraphData transform + color mapping |
| `src/test/graph.test.tsx` | **Create** | Graph page tests (search, filter, canvas render) |

### Stream D: Panels, Curation & Export (~12 files)

| File | Action | Description |
|---|---|---|
| `src/features/edges/queries.ts` | **Create** | Query options for edge detail, curation mutation |
| `src/features/edges/hooks.ts` | **Create** | `useEdgeDetail`, `useCurateEdge` hooks |
| `src/components/panels/NodeDetailPanel.tsx` | **Create** | Right sheet with node metadata, aliases, neighbors |
| `src/components/panels/EdgeDetailPanel.tsx` | **Create** | Right sheet with evidence, curation controls |
| `src/components/panels/EvidenceAccordion.tsx` | **Create** | Expandable evidence items with file/locator/detail |
| `src/components/panels/CurationControls.tsx` | **Create** | Confirm/reject radio group + note textarea + save |
| `src/components/panels/NeighborList.tsx` | **Create** | Compact list of neighbor nodes (clickable for navigation) |
| `src/components/common/ExportModal.tsx` | **Create** | Export dialog with format, scope, filter selection |
| `src/components/common/StatusBadge.tsx` | **Create** | Reusable status badge (discovered/confirmed/rejected) |
| `src/components/common/ConfidenceBadge.tsx` | **Create** | Color-coded confidence badge (high/medium/low) |
| `src/features/graph/export.ts` | **Create** | Export download handler (triggers browser download) |
| `src/test/panels.test.tsx` | **Create** | Panel + curation + export tests |

---

## 9. Conventions & Non-Negotiable Rules

| # | Rule |
|---|---|
| 1 | **No framer-motion** — Tailwind `transition-*` and Radix `data-state` animations only |
| 2 | **Search-first graph UX** — no default mega-graph; user must search or select a node first |
| 3 | **State-driven panels** — detail panels are controlled by React state, not DOM handlers on graph |
| 4 | **Custom graph tooltip** — use absolutely positioned `<div>`, NOT shadcn Tooltip on graph elements |
| 5 | **Handwritten API client** — use `lib/api.ts` until Phase 3 codegen replaces it |
| 6 | **curated_by from auth only** — never accept actor identity from UI input; backend resolves from token |
| 7 | **Frontend stays in one app** — no package extraction; shared types in `types/`, shared UI in `components/` |
| 8 | **TanStack Query for all server state** — no useEffect data fetching; every API call goes through useQuery/useMutation |
| 9 | **Query key factories** — each feature defines a `keys` object (§7.4) for cache management |
| 10 | **Sonner for toasts** — all user-facing success/error messages use `toast.success()` / `toast.error()` |
| 11 | **Path alias `@/`** — all imports use `@/` alias, not relative `../` paths |
| 12 | **Component file naming** — PascalCase for components (`ScanTable.tsx`), camelCase for hooks/utils (`usePagination.ts`) |
| 13 | **Feature folder pattern** — API queries in `features/<name>/queries.ts`, mutations in `mutations.ts`, hooks in `hooks.ts` |
| 14 | **Test file placement** — feature tests in `src/test/<feature>.test.tsx` or co-located `*.test.tsx` |
| 15 | **Pagination envelope** — all paginated responses use `Paginated<T>` generic type |
| 16 | **Error handling** — ApiError from `lib/api.ts` is caught in mutation `onError`, shown via toast |
| 17 | **No new npm runtime packages** beyond what shadcn/ui components install (react-hook-form, zod, @hookform/resolvers are brought in by the `form` component). `date-fns` is approved for timestamp formatting |

---

## 10. Risk Mitigations

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| SSE connection drops in long-running scans | Medium | Medium | Exponential backoff reconnection in `lib/sse.ts`; reconnect resumes from current state |
| Graph canvas performance with 200+ nodes | Medium | High | Search-first UX limits initial payload; depth caps at 3; `zoomToFit` on data change |
| Type drift between frontend types and backend schemas | High | Medium | Types mirror Pydantic schemas exactly; Phase 3 codegen will auto-generate |
| Stale query cache during SSE updates | Medium | Medium | SSE hook writes directly to query cache; `invalidateQueries` on reconnect |
| Panel state conflicts during rapid graph navigation | Low | Low | Single `GraphSelection` state; panel content keyed by selected ID |
| Export timeout for large datasets | Low | Medium | Backend streams response; frontend triggers browser download, doesn't buffer in memory |
| shadcn/ui component version conflicts | Low | Low | All components from same shadcn version; no manual edits to `ui/` files |
| Mobile responsiveness not tested | Medium | Low | MVP targets desktop; `useIsMobile` hook exists for future responsive work |

---

## 11. What is NOT Included in Phase 2

| Item | Reason | When |
|---|---|---|
| OpenAPI client generation | API shapes still stabilizing | Phase 3 |
| `packages/api-client` population | Depends on stable OpenAPI spec | Phase 3 |
| Contract drift CI checks | Needs generated client | Phase 3 |
| Full Terraform/CloudFormation parsing UI | Backend stub only in MVP | Post-MVP |
| SSO / Entra ID login | MVP uses shared token | Post-MVP |
| Multi-language analyzer results | Backend scope is Spring Boot only | Post-MVP |
| Graph layout persistence (save positions) | Nice-to-have | Post-MVP |
| Keyboard shortcuts for graph navigation | Nice-to-have | Post-MVP |
| Bulk edge curation | Single-edge curation first | Post-MVP |
| Migration wave planning UI | Out of MVP scope | Post-MVP |
| Mobile-responsive layout | Desktop-first MVP | Post-MVP |
| Performance profiling / bundle optimization | Phase 4 readiness | Phase 4 |
| End-to-end Playwright/Cypress tests | Manual smoke testing in Phase 2 | Phase 4 |
