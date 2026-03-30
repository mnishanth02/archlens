# Phase 2 — Cross-Model Review Errata

> **Date**: 2026-03-30
> **Reviewers**: GPT-5.4, Claude Sonnet 4.6, Claude Opus 4.6
> **Documents reviewed**: `phase-2-stream-b-scan-management.md`, `phase-2-stream-c-graph-explorer.md`, `phase-2-stream-d-panels-export.md`, plus supporting Phase 2 plan context
> **Status**: Stream-document errata identified; overview-only fixes are tracked separately

---

## Summary

The 3-model review found a concentrated set of cross-stream implementation risks in the Phase 2 stream documents. The most serious issues are frontend/runtime contract mismatches: cache updates that never reach paginated queries, graph tooltip math using simulation coordinates instead of screen coordinates, filter serialization that silently drops multi-select state, and multiple Stream D examples that assume an Axios-style API client even though the real `api.ts` returns parsed JSON directly.

These issues do not undermine the overall Phase 2 architecture, but they do require targeted document corrections before implementation proceeds. The fixes are localized and mostly involve aligning the stream documents with the existing frontend infrastructure, shared type boundaries, and backend API contracts.

---

## Critical Issues (🔴)

| Issue | Resolution Status | Fixed In |
|---|---|---|
| E1 | Pending | `phase-2-stream-b-scan-management.md` |
| E2 | Pending | `phase-2-stream-c-graph-explorer.md` |
| E3 | Pending | `phase-2-stream-c-graph-explorer.md` |
| E4 | Pending | `phase-2-stream-d-panels-export.md` |
| E5 | Pending | `phase-2-stream-d-panels-export.md` |
| E6 | Pending | `phase-2-stream-c-graph-explorer.md` |
| E7 | Pending | `phase-2-stream-d-panels-export.md` |

### E1: Stream B SSE cache key mismatch
- **Document**: `phase-2-stream-b-scan-management.md` (§5.2)
- **Problem**: `useSSE` updates repo data with `queryClient.setQueryData(scanKeys.repos(scanId), ...)`, but the actual paginated query key is `[...scanKeys.repos(scanId), params]`. As written, SSE repo updates will never hit cached paginated queries, so live updates will appear broken.
- **Fix**: Use `queryClient.setQueriesData({ queryKey: scanKeys.repos(scanId) }, ...)` so paginated keys are matched by prefix, or invalidate the repo queries instead of using `setQueryData`.

### E2: Stream C tooltip positioning uses simulation coordinates, not screen coordinates
- **Document**: `phase-2-stream-c-graph-explorer.md` (§4.7, §4.11, §4.13)
- **Problem**: `handleNodeHover` uses `node.x` / `node.y` for tooltip placement. Those values are force-graph simulation coordinates, not browser screen pixels, so the tooltip will render in the wrong place when the graph is zoomed or panned.
- **Fix**: Convert graph coordinates with `fgRef.current.graph2ScreenCoords(node.x, node.y)`, or position the tooltip from `event.clientX` / `event.clientY` captured by the hover callback.

### E3: Stream C filter encoding is broken for multi-select filters
- **Document**: `phase-2-stream-c-graph-explorer.md` (§4.5)
- **Problem**: The UI exposes multi-select checkboxes for edge status and confidence, but `filtersToQueryParams` only sends the parameter when exactly one value is selected. With the default status state (`discovered` + `confirmed`), no `status` parameter is sent, so rejected edges leak back into the graph.
- **Fix**: Always encode partially selected multi-value filters as comma-separated lists. For example: `if (statuses.size > 0 && statuses.size < 3) params.status = [...statuses].join(",")`. Omit the parameter only when all values are selected, which means "no filter."

### E4: Stream D uses Axios-style `.data` access that does not match `api.ts`
- **Document**: `phase-2-stream-d-panels-export.md` (§3.1-§3.5)
- **Problem**: Several query functions do `const response = await api.get<T>(...); return response.data`. The real `lib/api.ts` returns `Promise<T>` directly, so `.data` is `undefined` at runtime.
- **Fix**: Remove `.data` access throughout Stream D. Query functions should return the result of `api.get<T>(...)` directly, for example: `queryFn: () => api.get<T>(path, params)`.

### E5: Stream D export handler uses `api.get()` for a binary download
- **Document**: `phase-2-stream-d-panels-export.md` (§3.13)
- **Problem**: `downloadExport()` calls `api.get(url, { responseType: "blob" })`, but `api.get()` always parses JSON and does not accept a `responseType` option. The documented implementation cannot download blobs successfully.
- **Fix**: Use raw `fetch()` for export downloads, including the auth header, then read the response as a blob:
  ```typescript
  const response = await fetch(url, {
    headers: { Authorization: `Bearer ${getToken()}` },
  });
  const blob = await response.blob();
  ```

### E6: Stream C performs subgraph-to-state synchronization during render
- **Document**: `phase-2-stream-c-graph-explorer.md` (§4.13)
- **Problem**: `GraphPage` calls `setGraphData(subgraph.graphData)` during render. That is a render-phase state update and will trigger warnings or failures in strict mode.
- **Fix**: Move the subgraph-to-local-state synchronization into a `useEffect` keyed on the incoming subgraph data.

### E7: Stream D export filters do not match backend export API parameters
- **Document**: `phase-2-stream-d-panels-export.md` (§3.13-§3.14)
- **Problem**: `ExportModal` models filters with singular fields like `node_type` and `edge_type`, but Stream C's `GraphFilterState` uses Sets. Separately, the backend `/api/v1/export/graph` endpoint only supports `root_node_id`, `depth`, `node_types`, and `edge_types` — not status, confidence, repo, or scan filters.
- **Fix**: Derive export request parameters from `GraphFilterState`, pass only backend-supported fields, and document in the UI that export scope can be broader than the currently visualized graph filters.

---

## Important Issues (🟡)

### E8: Stream B import path errors
- **Documents**: `phase-2-stream-b-scan-management.md` (§2, §5.2)
- **Problem**: The document references `@/lib/auth` and `src/lib/queryClient.ts`, but the actual project paths are `@/features/auth/tokenStore` and `src/lib/query-client.ts`.
- **Fix**: Correct all import paths to the real module locations.

### E9: Stream D type imports come from the wrong location
- **Documents**: `phase-2-stream-d-panels-export.md` (§2, §3.1-§3.14)
- **Problem**: Stream D imports API-contract types such as `NodeOut` and `EdgeOut` from `@/types/graph`, while the shared convention used by the overview and Stream C keeps API-mirroring types in `@/types/index.ts`. This creates cross-stream import drift.
- **Fix**: Keep API-mirroring types in `@/types`, and keep frontend-only graph types (`GraphNode`, `GraphLink`, `GraphData`, `GraphSelection`) in `@/types/graph`. Stream D should import API types from `@/types`.

### E10: Stream D triggers side effects during render
- **Documents**: `phase-2-stream-d-panels-export.md` (§3.11-§3.12)
- **Problem**: `NodeDetailPanel` and `EdgeDetailPanel` call `toast.error()` and `onClose()` directly in the render path when `isError` is true. That causes repeated toasts and repeated close attempts on every re-render.
- **Fix**: Move 404 and error side effects into `useEffect(() => { if (isError) { toast.error(...); onClose(); } }, [isError])`.

### E11: Stream C expand-on-demand ignores active filters
- **Documents**: `phase-2-stream-c-graph-explorer.md` (§4.4, §4.6)
- **Problem**: `neighborOptions()` sends only `direction` and `depth`. It does not include edge type, status, or confidence filters, so expansion can reintroduce edges the user has filtered out.
- **Fix**: Pass current filter values into the neighbor query wherever the backend supports them. For unsupported filters, apply equivalent client-side filtering after the merge.

### E12: Stream D error handling uses Axios response patterns
- **Document**: `phase-2-stream-d-panels-export.md` (§3.11)
- **Problem**: The document checks `(error as any).response?.status === 404`, but `lib/api.ts` uses an `ApiError` shape with `error.status` directly. The documented error handling will miss 404s.
- **Fix**: Use `error instanceof ApiError && error.status === 404`.

### E13: Stream C `useExpandNode` bypasses TanStack Query cache
- **Document**: `phase-2-stream-c-graph-explorer.md` (§4.6)
- **Problem**: `useExpandNode` calls `opts.queryFn(undefined as never)` directly. That bypasses TanStack Query cache behavior and is brittle if the query function signature changes.
- **Fix**: Use `queryClient.fetchQuery(neighborOptions(nodeId))` instead.

---

## Minor Issues (🟢)

### E14: Stream D `StatusBadge` uses a non-existent `success` variant
- **Document**: `phase-2-stream-d-panels-export.md` (§3.6)
- **Problem**: The documented badge uses `variant="success"`, but that variant does not exist in the current shadcn `Badge` implementation.
- **Fix**: Use `variant="outline"` with a status-specific class name such as `bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200`.

### E15: Stream D neighbor example includes `aliases` even though `NeighborResponse` returns `NodeOut`
- **Document**: `phase-2-stream-d-panels-export.md` (§1)
- **Problem**: The example payload includes `aliases`, but the described response shape is `NodeOut`, which does not include aliases in that context.
- **Fix**: Update the example response so it matches the actual `NodeOut` shape.

### E16: Stream D `NodeDetailPanel` links to a non-existent `/repos/` route
- **Document**: `phase-2-stream-d-panels-export.md` (§3.11)
- **Problem**: The panel links repository IDs to `/repos/...`, but no such route exists in the current frontend plan.
- **Fix**: Render `repo_id` as plain text until a repository detail route exists.

### E17: Stream B formats dates without safe ISO parsing
- **Document**: `phase-2-stream-b-scan-management.md` (§5.8)
- **Problem**: The document uses `new Date(string)` for ISO timestamps. That can be inconsistent across browsers.
- **Fix**: Use `parseISO()` from `date-fns` before formatting.

### E18: Stream C `GraphLegend` duplicates the color map from `graph-transform.ts`
- **Document**: `phase-2-stream-c-graph-explorer.md` (§4.10)
- **Problem**: The legend defines its own node and edge colors instead of using the same source as graph rendering. This invites drift between the legend and the actual graph.
- **Fix**: Import `getLinkColor` and `getNodeColor` from `@/lib/graph-transform` instead of redefining the mappings locally.

### E19: Stream B numeric query params may fail TypeScript checks
- **Document**: `phase-2-stream-b-scan-management.md` (§5.3)
- **Problem**: Numeric query parameters are passed as numbers even though the API helper expects string values in query param records.
- **Fix**: Stringify numeric params explicitly, for example `page: String(filters.page)`.

### E20: Missing `slider` in the shadcn install list
- **Document**: `phase-2-overview.md` (§7.1)
- **Problem**: The install command omits `slider`, even though `CreateScanDialog` depends on it. This is an overview-side omission with direct stream impact.
- **Fix**: Add `slider` to the documented shadcn install command.

### E21: Existing `DEPENDS_ON` in `types/index.ts` must be replaced with `CONTAINS`
- **Document**: Cross-cutting existing code
- **Problem**: Shared frontend types still carry `DEPENDS_ON`, which conflicts with the Phase 2 graph model expectations.
- **Fix**: When expanding `types/index.ts`, explicitly replace `DEPENDS_ON` with `CONTAINS`.

---

## Summary Matrix

| Issue | Severity | Affected Document(s) | Section(s) | Exact Fix |
|---|---|---|---|---|
| E1 | Critical | `phase-2-stream-b-scan-management.md` | §5.2 | Use `setQueriesData({ queryKey: scanKeys.repos(scanId) }, ...)` or invalidate by prefix instead of `setQueryData(scanKeys.repos(scanId), ...)`. |
| E2 | Critical | `phase-2-stream-c-graph-explorer.md` | §4.7, §4.11, §4.13 | Convert graph coordinates with `graph2ScreenCoords(...)` or use event client coordinates for tooltip placement. |
| E3 | Critical | `phase-2-stream-c-graph-explorer.md` | §4.5 | Serialize partial multi-select filters as comma-separated values; omit only when all values are selected. |
| E4 | Critical | `phase-2-stream-d-panels-export.md` | §3.1-§3.5 | Remove Axios-style `.data`; return `api.get<T>(...)` results directly. |
| E5 | Critical | `phase-2-stream-d-panels-export.md` | §3.13 | Use raw `fetch()` plus auth header and `response.blob()` for binary downloads. |
| E6 | Critical | `phase-2-stream-c-graph-explorer.md` | §4.13 | Move subgraph-to-state synchronization into `useEffect`. |
| E7 | Critical | `phase-2-stream-d-panels-export.md` | §3.13-§3.14 | Derive export params from `GraphFilterState`, pass only backend-supported fields, and document scope differences. |
| E8 | Important | `phase-2-stream-b-scan-management.md` | §2, §5.2 | Fix imports to `@/features/auth/tokenStore` and `src/lib/query-client.ts`. |
| E9 | Important | `phase-2-stream-d-panels-export.md` | §2, §3.1-§3.14 | Import API types from `@/types`; keep frontend-only graph types in `@/types/graph`. |
| E10 | Important | `phase-2-stream-d-panels-export.md` | §3.11-§3.12 | Move toast/close side effects into `useEffect`. |
| E11 | Important | `phase-2-stream-c-graph-explorer.md` | §4.4, §4.6 | Include supported filters in neighbor expansion and post-filter unsupported ones client-side. |
| E12 | Important | `phase-2-stream-d-panels-export.md` | §3.11 | Use `error instanceof ApiError && error.status === 404`. |
| E13 | Important | `phase-2-stream-c-graph-explorer.md` | §4.6 | Replace direct `queryFn(...)` calls with `queryClient.fetchQuery(...)`. |
| E14 | Minor | `phase-2-stream-d-panels-export.md` | §3.6 | Replace nonexistent `success` badge variant with `outline` + custom status classes. |
| E15 | Minor | `phase-2-stream-d-panels-export.md` | §1 | Update the neighbor example to match `NodeOut` and remove `aliases`. |
| E16 | Minor | `phase-2-stream-d-panels-export.md` | §3.11 | Render `repo_id` as plain text until a repo route exists. |
| E17 | Minor | `phase-2-stream-b-scan-management.md` | §5.8 | Use `parseISO()` instead of `new Date(string)`. |
| E18 | Minor | `phase-2-stream-c-graph-explorer.md` | §4.10 | Reuse `getLinkColor` / `getNodeColor` from `@/lib/graph-transform`. |
| E19 | Minor | `phase-2-stream-b-scan-management.md` | §5.3 | Stringify numeric query params. |
| E20 | Minor | `phase-2-overview.md` | §7.1 | Add `slider` to the shadcn install command. |
| E21 | Minor | Cross-cutting existing code | N/A | Replace `DEPENDS_ON` with `CONTAINS` in `types/index.ts` when updating shared types. |
