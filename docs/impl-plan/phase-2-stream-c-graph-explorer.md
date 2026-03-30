# Phase 2 – Stream C: Graph Explorer + Search + Filters + Legends + Expand-on-Demand

> **Status**: Ready for implementation
> **Phase**: 2 (Frontend Core)
> **Depends on**: Phase 2 cross-cutting work (shared types, hooks, shadcn installs); Phase 1 Stream C backend (graph endpoints)
> **Files touched**: 12 new + 2 edited (see §3 File Inventory)
> **Downstream**: Stream D (Panels & Export) depends on the `GraphSelection` type and setter exported from this stream

---

## 0. Scope & Goals

Stream C delivers the **Graph Explorer** page at `/graph` — the primary architecture
visualisation surface of ArchLens. The page follows a **search-first, service-centric**
UX: no default mega-graph is rendered on load. The user must search for a node (or
select from filtered results) before the canvas appears.

### Goals

1. Command-palette search against `GET /api/v1/nodes?q=` with debounced input.
2. Force-directed 2D graph canvas (`react-force-graph-2d`) rendering nodes and edges.
3. Client-side filter panel (node types, edge types, edge status, confidence, depth).
4. Persistent colour/shape legend and zoom toolbar.
5. Expand-on-demand: double-click a node to fetch its neighbours and merge them into the existing graph.
6. `GraphSelection` state contract consumed by Stream D's detail panels.
7. Data-transform layer converting backend `SubgraphResponse` / `NeighborResponse` to `react-force-graph-2d` `GraphData`.

### Non-Goals (deferred)

- Node/edge detail panels and curation (Stream D).
- Export modal (Stream D).
- URL-persisted filter state (future enhancement).
- 3D graph rendering.
- Graph layout algorithms beyond the built-in force simulation.

---

## 1. Prerequisites

| # | Prerequisite | Verification |
|---|---|---|
| 1 | Phase 1 Stream C backend endpoints operational | `cd apps/api && pytest tests/ -k "graph" -v` — all green |
| 2 | Cross-cutting types expanded in `types/index.ts` | `NodeOut`, `EdgeOut`, `SubgraphResponse`, `NeighborResponse` present |
| 3 | shadcn/ui components installed | `command`, `switch`, `accordion`, `dropdown-menu`, `badge`, `tabs`, `separator`, `checkbox` present in `components/ui/` |
| 4 | `react-force-graph-2d` installed | `pnpm --filter @archlens/web exec node -e "require('react-force-graph-2d')"` exits 0 |
| 5 | Frontend scaffold builds | `pnpm web:build` from repo root — success |
| 6 | `useDebounce` hook exists | `hooks/useDebounce.ts` present (created in cross-cutting) |

---

## 2. Canonical Data Types

This stream uses the **canonical types** defined in Phase 1 Stream C. The TypeScript
mirrors are specified in Phase 2 Overview §7.2 and must exist in `types/index.ts`
before Stream C work begins.

| Backend Type | TypeScript Type | Notes |
|---|---|---|
| `NodeOut` | `NodeOut` | `metadata` is `Record<string, unknown>` |
| `NodeDetail` | `NodeDetail extends NodeOut` | Adds `aliases: NodeAliasOut[]` |
| `EdgeOut` | `EdgeOut` | `evidence` is `Array<Record<string, unknown>>` |
| `EdgeDetail` | `EdgeDetail extends EdgeOut` | Adds `source_name`, `target_name` |
| `SubgraphResponse` | `SubgraphResponse` | `{ nodes: NodeOut[]; edges: EdgeOut[] }` |
| `NeighborResponse` | `NeighborResponse` | `{ root: string; nodes: NodeOut[]; edges: EdgeOut[] }` |

### Force-graph-specific types (new in this stream)

```typescript
// Defined in src/types/graph.ts (new file)

import type { NodeType, EdgeType, EdgeStatus } from "@/types";

/** Node shape consumed by react-force-graph-2d */
export interface GraphNode {
  id: string;
  name: string;
  type: NodeType;
  repo_id: string | null;
  metadata: Record<string, unknown>;
  x?: number;
  y?: number;
  color?: string;
}

/** Link shape consumed by react-force-graph-2d */
export interface GraphLink {
  source: string;
  target: string;
  id: string;
  type: EdgeType;
  status: EdgeStatus;
  confidence: string;
  color?: string;
}

/** Top-level data prop for ForceGraph2D */
export interface GraphData {
  nodes: GraphNode[];
  links: GraphLink[];
}

/**
 * Selection contract between Stream C (graph) and Stream D (panels).
 * When the user clicks a node or edge, Stream C sets this state;
 * Stream D's detail panels react to it.
 */
export type GraphSelection =
  | { kind: "node"; nodeId: string }
  | { kind: "edge"; edgeId: string }
  | null;
```

---

## 3. File Inventory

| # | File | Action | Description |
|---|---|---|---|
| 1 | `src/types/graph.ts` | **Create** | `GraphNode`, `GraphLink`, `GraphData`, `GraphSelection` types |
| 2 | `src/lib/graph-transform.ts` | **Create** | `transformSubgraph`, `mergeGraphData`, `getNodeColor`, `getLinkColor`, `getNodeShape` |
| 3 | `src/hooks/useDebounce.ts` | **Create** | Generic debounce hook (if not created by cross-cutting) |
| 4 | `src/features/graph/queries.ts` | **Create** | TanStack Query option factories: `graphKeys`, `subgraphOptions`, `nodeSearchOptions`, `neighborOptions` |
| 5 | `src/features/graph/hooks.ts` | **Create** | `useSubgraph`, `useNodeSearch`, `useGraphFilters`, `useExpandNode` |
| 6 | `src/features/graph/state.ts` | **Create** | `GraphFilterState` type, `DEFAULT_FILTERS`, filter reducer/helpers, expanded-nodes tracker |
| 7 | `src/components/graph/GraphCanvas.tsx` | **Create** | `react-force-graph-2d` wrapper with custom rendering |
| 8 | `src/components/graph/GraphSearch.tsx` | **Create** | Command-palette node search |
| 9 | `src/components/graph/GraphFilters.tsx` | **Create** | Collapsible sidebar filter panel |
| 10 | `src/components/graph/GraphLegend.tsx` | **Create** | Compact colour/shape legend strip |
| 11 | `src/components/graph/GraphTooltip.tsx` | **Create** | Absolutely positioned hover tooltip |
| 12 | `src/components/graph/GraphToolbar.tsx` | **Create** | Zoom / fit / reset controls |
| 13 | `src/pages/graph/GraphPage.tsx` | **Edit** | Replace placeholder with full graph explorer layout |
| 14 | `src/test/graph-transform.test.ts` | **Create** | Unit tests for transform functions |
| 15 | `src/test/graph.test.tsx` | **Create** | Integration tests for GraphPage + components |

---

## 4. File-by-File Specification

### 4.1 `src/types/graph.ts`

Force-graph-specific types. Kept separate from the shared API types in `types/index.ts`
because they are a frontend-only concern (the backend never sees `GraphNode` or `GraphLink`).

```typescript
import type { NodeType, EdgeType, EdgeStatus, Confidence } from "@/types";

// ── Force-graph shapes ──────────────────────────────────────────────────────

export interface GraphNode {
  id: string;
  name: string;
  type: NodeType;
  repo_id: string | null;
  metadata: Record<string, unknown>;
  x?: number;
  y?: number;
  color?: string;
}

export interface GraphLink {
  source: string;
  target: string;
  id: string;
  type: EdgeType;
  status: EdgeStatus;
  confidence: string;
  color?: string;
}

export interface GraphData {
  nodes: GraphNode[];
  links: GraphLink[];
}

// ── Selection contract (shared with Stream D) ────────────────────────────────

export type GraphSelection =
  | { kind: "node"; nodeId: string }
  | { kind: "edge"; edgeId: string }
  | null;

// ── Filter state ─────────────────────────────────────────────────────────────

export interface GraphFilterState {
  rootNodeId: string | null;
  depth: 1 | 2 | 3;
  nodeTypes: Set<NodeType>;
  edgeTypes: Set<EdgeType>;
  edgeStatuses: Set<EdgeStatus>;
  confidences: Set<Confidence>;
  repoId: string | null;
  scanId: string | null;
  searchQuery: string;
}

// ── Query parameter shape (mirrors GraphQueryParams on backend) ──────────────

export interface GraphQueryParams {
  root_node_id?: string;
  depth?: number;
  node_types?: string;
  edge_types?: string;
  status?: string;
  confidence?: string;
  repo_id?: string;
  scan_id?: string;
  q?: string;
}
```

### 4.2 `src/lib/graph-transform.ts`

Pure functions — no React imports, no side effects, fully unit-testable.

```typescript
import type { NodeOut, EdgeOut, SubgraphResponse } from "@/types";
import type { GraphNode, GraphLink, GraphData } from "@/types/graph";
import type { NodeType, EdgeType, EdgeStatus } from "@/types";

// ── Colour maps ──────────────────────────────────────────────────────────────

const NODE_COLORS: Record<NodeType, string> = {
  Repository: "#6366f1",    // indigo-500
  Service: "#3b82f6",       // blue-500
  Database: "#f59e0b",      // amber-500
  Topic: "#8b5cf6",         // violet-500
  ExternalSystem: "#ef4444", // red-500
  CloudResource: "#10b981", // emerald-500
};

const LINK_COLORS: Record<EdgeStatus, string> = {
  discovered: "#9ca3af",    // gray-400
  confirmed: "#22c55e",     // green-500
  rejected: "#ef4444",      // red-500
};

export function getNodeColor(type: NodeType): string {
  return NODE_COLORS[type] ?? "#6b7280";
}

export function getLinkColor(status: EdgeStatus): string {
  return LINK_COLORS[status] ?? "#9ca3af";
}

// ── Shape identifiers (used by nodeCanvasObject) ─────────────────────────────

export type NodeShape = "circle" | "square" | "diamond" | "triangle" | "pentagon" | "hexagon";

const NODE_SHAPES: Record<NodeType, NodeShape> = {
  Service: "circle",
  Database: "square",
  Topic: "diamond",
  ExternalSystem: "triangle",
  CloudResource: "pentagon",
  Repository: "hexagon",
};

export function getNodeShape(type: NodeType): NodeShape {
  return NODE_SHAPES[type] ?? "circle";
}

// ── Transform API response → force-graph data ───────────────────────────────

function toGraphNode(node: NodeOut): GraphNode {
  return {
    id: node.id,
    name: node.name,
    type: node.type as NodeType,
    repo_id: node.repo_id,
    metadata: node.metadata,
    color: getNodeColor(node.type as NodeType),
  };
}

function toGraphLink(edge: EdgeOut): GraphLink {
  return {
    // CRITICAL: react-force-graph uses `source`/`target`, not `source_id`/`target_id`
    source: edge.source_id,
    target: edge.target_id,
    id: edge.id,
    type: edge.type as EdgeType,
    status: edge.status as EdgeStatus,
    confidence: edge.confidence,
    color: getLinkColor(edge.status as EdgeStatus),
  };
}

export function transformSubgraph(response: SubgraphResponse): GraphData {
  return {
    nodes: response.nodes.map(toGraphNode),
    links: response.edges.map(toGraphLink),
  };
}

/**
 * Merge new subgraph data into existing graph data.
 * Deduplicates by ID — existing entries are kept (not overwritten).
 * Returns a **new** object reference so React/force-graph detects the change.
 */
export function mergeGraphData(
  existing: GraphData,
  addition: SubgraphResponse,
): GraphData {
  const existingNodeIds = new Set(existing.nodes.map((n) => n.id));
  const existingLinkIds = new Set(existing.links.map((l) => l.id));

  const newNodes = addition.nodes
    .filter((n) => !existingNodeIds.has(n.id))
    .map(toGraphNode);

  const newLinks = addition.edges
    .filter((e) => !existingLinkIds.has(e.id))
    .map(toGraphLink);

  return {
    nodes: [...existing.nodes, ...newNodes],
    links: [...existing.links, ...newLinks],
  };
}

// ── Canvas drawing helpers ───────────────────────────────────────────────────

/**
 * Draw a node shape on a 2D canvas context.
 * Called from nodeCanvasObject callback.
 */
export function drawNodeShape(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  size: number,
  shape: NodeShape,
  color: string,
): void {
  ctx.fillStyle = color;
  ctx.beginPath();

  switch (shape) {
    case "circle":
      ctx.arc(x, y, size, 0, 2 * Math.PI);
      break;
    case "square":
      ctx.rect(x - size, y - size, size * 2, size * 2);
      break;
    case "diamond":
      ctx.moveTo(x, y - size * 1.3);
      ctx.lineTo(x + size, y);
      ctx.lineTo(x, y + size * 1.3);
      ctx.lineTo(x - size, y);
      break;
    case "triangle":
      ctx.moveTo(x, y - size * 1.2);
      ctx.lineTo(x + size * 1.1, y + size * 0.8);
      ctx.lineTo(x - size * 1.1, y + size * 0.8);
      break;
    case "pentagon": {
      const angle = (2 * Math.PI) / 5;
      for (let i = 0; i < 5; i++) {
        const px = x + size * Math.sin(i * angle);
        const py = y - size * Math.cos(i * angle);
        if (i === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      }
      break;
    }
    case "hexagon": {
      const hexAngle = (2 * Math.PI) / 6;
      for (let i = 0; i < 6; i++) {
        const px = x + size * Math.sin(i * hexAngle);
        const py = y - size * Math.cos(i * hexAngle);
        if (i === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      }
      break;
    }
  }

  ctx.closePath();
  ctx.fill();
}
```

### 4.3 `src/hooks/useDebounce.ts`

> **Note**: This hook may already be created by the cross-cutting task. If so, skip
> this file. The specification is included here for completeness.

```typescript
import { useEffect, useState } from "react";

/**
 * Debounce a value by `delayMs` milliseconds.
 * Returns the debounced value — updates only after the caller stops changing
 * the input for the specified delay.
 */
export function useDebounce<T>(value: T, delayMs = 300): T {
  const [debounced, setDebounced] = useState(value);

  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), delayMs);
    return () => clearTimeout(timer);
  }, [value, delayMs]);

  return debounced;
}
```

### 4.4 `src/features/graph/queries.ts`

TanStack Query option factories. These return `queryOptions()` objects, never raw
`useQuery` calls — the hooks in `hooks.ts` compose these.

```typescript
import { queryOptions } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { SubgraphResponse, NeighborResponse, NodeOut, Paginated } from "@/types";
import type { GraphQueryParams } from "@/types/graph";

// ── Query key factory ────────────────────────────────────────────────────────

export const graphKeys = {
  all: ["graph"] as const,
  subgraph: (params: GraphQueryParams) =>
    [...graphKeys.all, "subgraph", params] as const,
  nodes: () => [...graphKeys.all, "nodes"] as const,
  nodeSearch: (q: string) =>
    [...graphKeys.all, "nodes", "search", q] as const,
  nodeDetail: (id: string) =>
    [...graphKeys.all, "nodes", id] as const,
  neighbors: (id: string, params?: Record<string, unknown>) =>
    [...graphKeys.all, "nodes", id, "neighbors", params] as const,
};

// ── Query option factories ───────────────────────────────────────────────────

export function subgraphOptions(params: GraphQueryParams) {
  return queryOptions({
    queryKey: graphKeys.subgraph(params),
    queryFn: () =>
      api.get<SubgraphResponse>("/api/v1/graph", params as Record<string, string>),
    enabled: !!params.root_node_id || !!params.q,
    staleTime: 30_000,
  });
}

export function nodeSearchOptions(q: string) {
  return queryOptions({
    queryKey: graphKeys.nodeSearch(q),
    queryFn: () =>
      api.get<Paginated<NodeOut>>("/api/v1/nodes", {
        q,
        page: "1",
        page_size: "10",
      }),
    enabled: q.length >= 2,
    staleTime: 10_000,
  });
}

export function neighborOptions(
  nodeId: string,
  direction: "in" | "out" | "both" = "both",
  depth: number = 1,
) {
  return queryOptions({
    queryKey: graphKeys.neighbors(nodeId, { direction, depth }),
    queryFn: () =>
      api.get<NeighborResponse>(`/api/v1/nodes/${nodeId}/neighbors`, {
        direction,
        depth: String(depth),
      }),
    enabled: !!nodeId,
    staleTime: 30_000,
  });
}
```

### 4.5 `src/features/graph/state.ts`

Filter state management, defaults, and helpers. Uses plain React state (not a reducer)
to keep complexity low. A reducer can be introduced if the number of actions grows.

```typescript
import type { NodeType, EdgeType, EdgeStatus, Confidence } from "@/types";
import type { GraphFilterState, GraphQueryParams } from "@/types/graph";

// ── All canonical values (used for "all checked" defaults) ───────────────────

export const ALL_NODE_TYPES: NodeType[] = [
  "Repository",
  "Service",
  "Database",
  "Topic",
  "ExternalSystem",
  "CloudResource",
];

export const ALL_EDGE_TYPES: EdgeType[] = [
  "CONTAINS",
  "CALLS",
  "USES_DB",
  "PUBLISHES_TO",
  "CONSUMES_FROM",
  "USES_CLOUD_RESOURCE",
];

export const ALL_EDGE_STATUSES: EdgeStatus[] = ["discovered", "confirmed", "rejected"];
export const ALL_CONFIDENCES: Confidence[] = ["high", "medium", "low"];

// ── Default filter state ─────────────────────────────────────────────────────

export const DEFAULT_FILTERS: GraphFilterState = {
  rootNodeId: null,
  depth: 1,
  nodeTypes: new Set(ALL_NODE_TYPES),
  edgeTypes: new Set(ALL_EDGE_TYPES),
  edgeStatuses: new Set<EdgeStatus>(["discovered", "confirmed"]), // rejected unchecked
  confidences: new Set(ALL_CONFIDENCES),
  repoId: null,
  scanId: null,
  searchQuery: "",
};

// ── Convert filter state → API query params ──────────────────────────────────

export function filtersToQueryParams(filters: GraphFilterState): GraphQueryParams {
  const params: GraphQueryParams = {};

  if (filters.rootNodeId) params.root_node_id = filters.rootNodeId;
  if (filters.depth !== 1) params.depth = filters.depth;

  // Only send if not "all selected" (avoids unnecessary query params)
  if (filters.nodeTypes.size < ALL_NODE_TYPES.length) {
    params.node_types = [...filters.nodeTypes].join(",");
  }
  if (filters.edgeTypes.size < ALL_EDGE_TYPES.length) {
    params.edge_types = [...filters.edgeTypes].join(",");
  }
  if (filters.edgeStatuses.size === 1) {
    params.status = [...filters.edgeStatuses][0];
  }
  if (filters.confidences.size === 1) {
    params.confidence = [...filters.confidences][0];
  }
  if (filters.repoId) params.repo_id = filters.repoId;
  if (filters.scanId) params.scan_id = filters.scanId;

  return params;
}

/**
 * Create a fresh copy of DEFAULT_FILTERS.
 * Sets are reference types — must be cloned to avoid shared mutation.
 */
export function resetFilters(): GraphFilterState {
  return {
    ...DEFAULT_FILTERS,
    nodeTypes: new Set(DEFAULT_FILTERS.nodeTypes),
    edgeTypes: new Set(DEFAULT_FILTERS.edgeTypes),
    edgeStatuses: new Set(DEFAULT_FILTERS.edgeStatuses),
    confidences: new Set(DEFAULT_FILTERS.confidences),
  };
}
```

### 4.6 `src/features/graph/hooks.ts`

Composition hooks that wire TanStack Query options to React state.

```typescript
import { useState, useCallback, useMemo, useRef } from "react";
import { useQuery } from "@tanstack/react-query";
import { subgraphOptions, nodeSearchOptions, neighborOptions } from "./queries";
import { filtersToQueryParams, resetFilters, DEFAULT_FILTERS } from "./state";
import { transformSubgraph, mergeGraphData } from "@/lib/graph-transform";
import { useDebounce } from "@/hooks/useDebounce";
import type { GraphData, GraphFilterState, GraphSelection } from "@/types/graph";
import type { SubgraphResponse } from "@/types";

// ── useNodeSearch ────────────────────────────────────────────────────────────

export function useNodeSearch() {
  const [rawQuery, setRawQuery] = useState("");
  const debouncedQuery = useDebounce(rawQuery, 300);
  const query = useQuery(nodeSearchOptions(debouncedQuery));

  return {
    rawQuery,
    setRawQuery,
    debouncedQuery,
    results: query.data?.items ?? [],
    isLoading: query.isLoading && debouncedQuery.length >= 2,
    isError: query.isError,
  };
}

// ── useGraphFilters ──────────────────────────────────────────────────────────

export function useGraphFilters() {
  const [filters, setFilters] = useState<GraphFilterState>(resetFilters);

  const queryParams = useMemo(() => filtersToQueryParams(filters), [filters]);

  const updateFilter = useCallback(
    <K extends keyof GraphFilterState>(key: K, value: GraphFilterState[K]) => {
      setFilters((prev) => ({ ...prev, [key]: value }));
    },
    [],
  );

  const reset = useCallback(() => setFilters(resetFilters()), []);

  return { filters, queryParams, updateFilter, reset, setFilters };
}

// ── useSubgraph ──────────────────────────────────────────────────────────────

export function useSubgraph(filters: GraphFilterState) {
  const queryParams = useMemo(() => filtersToQueryParams(filters), [filters]);
  const query = useQuery(subgraphOptions(queryParams));

  const graphData: GraphData | null = useMemo(() => {
    if (!query.data) return null;
    return transformSubgraph(query.data);
  }, [query.data]);

  return {
    graphData,
    isLoading: query.isLoading,
    isError: query.isError,
    error: query.error,
    refetch: query.refetch,
  };
}

// ── useExpandNode ────────────────────────────────────────────────────────────

export function useExpandNode(
  currentData: GraphData | null,
  setGraphData: (data: GraphData) => void,
) {
  const expandedIds = useRef(new Set<string>());

  const expand = useCallback(
    async (nodeId: string) => {
      if (expandedIds.current.has(nodeId) || !currentData) return;
      expandedIds.current.add(nodeId);

      // Fetch neighbors via the query client (imperative fetch)
      const opts = neighborOptions(nodeId, "both", 1);
      const data = await opts.queryFn(undefined as never);
      if (!data) return;

      const merged = mergeGraphData(currentData, {
        nodes: data.nodes,
        edges: data.edges,
      });
      setGraphData(merged);
    },
    [currentData, setGraphData],
  );

  const isExpanded = useCallback(
    (nodeId: string) => expandedIds.current.has(nodeId),
    [],
  );

  const resetExpanded = useCallback(() => {
    expandedIds.current.clear();
  }, []);

  return { expand, isExpanded, resetExpanded };
}

// ── useGraphSelection ────────────────────────────────────────────────────────

export function useGraphSelection() {
  const [selection, setSelection] = useState<GraphSelection>(null);

  const selectNode = useCallback((nodeId: string) => {
    setSelection({ kind: "node", nodeId });
  }, []);

  const selectEdge = useCallback((edgeId: string) => {
    setSelection({ kind: "edge", edgeId });
  }, []);

  const clearSelection = useCallback(() => {
    setSelection(null);
  }, []);

  return { selection, setSelection, selectNode, selectEdge, clearSelection };
}
```

### 4.7 `src/components/graph/GraphCanvas.tsx`

The core canvas component. Wraps `ForceGraph2D` and exposes imperative methods
via a forwarded ref.

```typescript
import {
  forwardRef,
  useCallback,
  useEffect,
  useImperativeHandle,
  useRef,
  useState,
} from "react";
import ForceGraph2D from "react-force-graph-2d";
import type { GraphData, GraphNode, GraphLink } from "@/types/graph";
import {
  drawNodeShape,
  getNodeColor,
  getNodeShape,
  getLinkColor,
} from "@/lib/graph-transform";
import type { NodeType, EdgeStatus } from "@/types";

// ── Public ref API ───────────────────────────────────────────────────────────

export interface GraphCanvasRef {
  zoomToFit: (ms?: number, padding?: number) => void;
  centerAt: (x: number, y: number, ms?: number) => void;
  zoom: (level: number, ms?: number) => void;
}

// ── Props ────────────────────────────────────────────────────────────────────

interface GraphCanvasProps {
  data: GraphData;
  onNodeClick?: (node: GraphNode) => void;
  onNodeHover?: (node: GraphNode | null) => void;
  onNodeDoubleClick?: (node: GraphNode) => void;
  onLinkClick?: (link: GraphLink) => void;
  onLinkHover?: (link: GraphLink | null) => void;
  selectedNodeId?: string | null;
}

// ── Component ────────────────────────────────────────────────────────────────

export const GraphCanvas = forwardRef<GraphCanvasRef, GraphCanvasProps>(
  function GraphCanvas(
    {
      data,
      onNodeClick,
      onNodeHover,
      onNodeDoubleClick,
      onLinkClick,
      onLinkHover,
      selectedNodeId,
    },
    ref,
  ) {
    const fgRef = useRef<any>(null);
    const containerRef = useRef<HTMLDivElement>(null);
    const [dimensions, setDimensions] = useState({ width: 800, height: 600 });

    // Expose imperative methods to parent via ref
    useImperativeHandle(ref, () => ({
      zoomToFit: (ms = 400, padding = 40) =>
        fgRef.current?.zoomToFit(ms, padding),
      centerAt: (x: number, y: number, ms = 400) =>
        fgRef.current?.centerAt(x, y, ms),
      zoom: (level: number, ms = 400) =>
        fgRef.current?.zoom(level, ms),
    }));

    // Responsive sizing via ResizeObserver
    useEffect(() => {
      const container = containerRef.current;
      if (!container) return;

      const observer = new ResizeObserver((entries) => {
        for (const entry of entries) {
          const { width, height } = entry.contentRect;
          if (width > 0 && height > 0) {
            setDimensions({ width: Math.floor(width), height: Math.floor(height) });
          }
        }
      });
      observer.observe(container);
      return () => observer.disconnect();
    }, []);

    // Auto-fit when data changes
    useEffect(() => {
      const timer = setTimeout(() => {
        fgRef.current?.zoomToFit(400, 40);
      }, 300); // wait for physics to settle slightly
      return () => clearTimeout(timer);
    }, [data]);

    // Custom node renderer
    const nodeCanvasObject = useCallback(
      (node: any, ctx: CanvasRenderingContext2D, globalScale: number) => {
        const size = 6;
        const type = node.type as NodeType;
        const color = getNodeColor(type);
        const shape = getNodeShape(type);
        const isSelected = node.id === selectedNodeId;

        // Selection ring
        if (isSelected) {
          ctx.beginPath();
          ctx.arc(node.x, node.y, size + 3, 0, 2 * Math.PI);
          ctx.strokeStyle = "#facc15"; // yellow-400
          ctx.lineWidth = 2 / globalScale;
          ctx.stroke();
        }

        // Node shape
        drawNodeShape(ctx, node.x, node.y, size, shape, color);

        // Label (only when zoomed in enough)
        if (globalScale >= 0.8) {
          const label = node.name as string;
          const fontSize = Math.max(12 / globalScale, 3);
          ctx.font = `${fontSize}px sans-serif`;
          ctx.textAlign = "center";
          ctx.textBaseline = "top";
          ctx.fillStyle = "#e5e7eb"; // gray-200
          ctx.fillText(label, node.x, node.y + size + 2);
        }
      },
      [selectedNodeId],
    );

    // Link styling
    const linkColor = useCallback((link: any) => {
      return getLinkColor(link.status as EdgeStatus);
    }, []);

    const linkWidth = useCallback((link: any) => {
      return link.confidence === "low" ? 0.5 : 1.5;
    }, []);

    const linkLineDash = useCallback((link: any) => {
      return link.confidence === "low" ? [4, 2] : [];
    }, []);

    // Double-click handler with single-click guard
    const lastClickTime = useRef(0);
    const handleNodeClick = useCallback(
      (node: any, event: MouseEvent) => {
        const now = Date.now();
        if (now - lastClickTime.current < 300) {
          // Double-click
          onNodeDoubleClick?.(node as GraphNode);
        } else {
          // Single-click (delayed to distinguish from double)
          setTimeout(() => {
            if (Date.now() - lastClickTime.current >= 300) {
              onNodeClick?.(node as GraphNode);
            }
          }, 300);
        }
        lastClickTime.current = now;
      },
      [onNodeClick, onNodeDoubleClick],
    );

    return (
      <div ref={containerRef} className="h-full w-full">
        <ForceGraph2D
          ref={fgRef}
          graphData={data}
          width={dimensions.width}
          height={dimensions.height}
          nodeCanvasObject={nodeCanvasObject}
          nodePointerAreaPaint={(node: any, color: string, ctx: CanvasRenderingContext2D) => {
            ctx.fillStyle = color;
            ctx.beginPath();
            ctx.arc(node.x, node.y, 8, 0, 2 * Math.PI);
            ctx.fill();
          }}
          onNodeClick={handleNodeClick}
          onNodeHover={(node: any) => onNodeHover?.(node as GraphNode | null)}
          onLinkClick={(link: any) => onLinkClick?.(link as GraphLink)}
          onLinkHover={(link: any) => onLinkHover?.(link as GraphLink | null)}
          linkColor={linkColor}
          linkWidth={linkWidth}
          linkLineDash={linkLineDash}
          linkDirectionalArrowLength={4}
          linkDirectionalArrowRelPos={0.95}
          cooldownTime={200}
          enableNodeDrag={true}
          minZoom={0.3}
          maxZoom={10}
        />
      </div>
    );
  },
);
```

**Key implementation details:**

- `width` and `height` are explicit numbers (not CSS) — measured via `ResizeObserver`.
- `nodeCanvasObject` draws custom shapes (circle, square, diamond, etc.) based on
  node type, with a selection ring for the currently-selected node.
- Labels render only when `globalScale >= 0.8` to avoid clutter at low zoom.
- Double-click detection uses a 300 ms window to distinguish from single-click.
- `cooldownTime={200}` limits physics simulation to avoid jarring animation.

### 4.8 `src/components/graph/GraphSearch.tsx`

Command-palette-style search using the shadcn `Command` component.

```typescript
import { useEffect, useRef } from "react";
import { Search } from "lucide-react";
import {
  Command,
  CommandInput,
  CommandList,
  CommandEmpty,
  CommandGroup,
  CommandItem,
} from "@/components/ui/command";
import { Badge } from "@/components/ui/badge";
import type { NodeOut } from "@/types";

interface GraphSearchProps {
  query: string;
  onQueryChange: (q: string) => void;
  results: NodeOut[];
  isLoading: boolean;
  onSelect: (node: NodeOut) => void;
}

export function GraphSearch({
  query,
  onQueryChange,
  results,
  isLoading,
  onSelect,
}: GraphSearchProps) {
  return (
    <Command className="rounded-lg border shadow-sm" shouldFilter={false}>
      <CommandInput
        placeholder="Search for a service, database, or topic…"
        value={query}
        onValueChange={onQueryChange}
      />
      <CommandList>
        {isLoading && (
          <div className="p-4 text-center text-sm text-muted-foreground">
            Searching…
          </div>
        )}

        {!isLoading && query.length >= 2 && results.length === 0 && (
          <CommandEmpty>No nodes found for &ldquo;{query}&rdquo;</CommandEmpty>
        )}

        {results.length > 0 && (
          <CommandGroup heading="Nodes">
            {results.map((node) => (
              <CommandItem
                key={node.id}
                value={node.id}
                onSelect={() => onSelect(node)}
                className="flex items-center gap-2"
              >
                <Search className="h-4 w-4 text-muted-foreground" />
                <span className="flex-1 truncate">{node.name}</span>
                <Badge variant="outline" className="text-xs">
                  {node.type}
                </Badge>
              </CommandItem>
            ))}
          </CommandGroup>
        )}
      </CommandList>
    </Command>
  );
}
```

**Key details:**

- `shouldFilter={false}` — filtering is done server-side via the `q` parameter,
  not by the Command component's built-in client-side filter.
- Input value is controlled by the parent (lifted to `useNodeSearch` hook).
- `onSelect` fires when the user picks a result; the parent sets `rootNodeId` and
  fetches the subgraph.

### 4.9 `src/components/graph/GraphFilters.tsx`

Collapsible sidebar filter panel. Uses shadcn `Accordion`, `Checkbox`, and `Badge`.

```typescript
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "@/components/ui/accordion";
import { Checkbox } from "@/components/ui/checkbox";
import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import {
  ALL_NODE_TYPES,
  ALL_EDGE_TYPES,
  ALL_EDGE_STATUSES,
  ALL_CONFIDENCES,
} from "@/features/graph/state";
import type { GraphFilterState } from "@/types/graph";
import type { NodeType, EdgeType, EdgeStatus, Confidence } from "@/types";

interface GraphFiltersProps {
  filters: GraphFilterState;
  onFilterChange: <K extends keyof GraphFilterState>(
    key: K,
    value: GraphFilterState[K],
  ) => void;
  onReset: () => void;
  className?: string;
}

// ── Generic set-toggle helper ────────────────────────────────────────────────

function toggleSetItem<T>(set: Set<T>, item: T): Set<T> {
  const next = new Set(set);
  if (next.has(item)) next.delete(item);
  else next.add(item);
  return next;
}

// ── Component ────────────────────────────────────────────────────────────────

export function GraphFilters({
  filters,
  onFilterChange,
  onReset,
  className,
}: GraphFiltersProps) {
  return (
    <div className={className}>
      <div className="flex items-center justify-between px-2 py-3">
        <h3 className="text-sm font-semibold">Filters</h3>
        <Button variant="ghost" size="sm" onClick={onReset}>
          Reset
        </Button>
      </div>

      <Separator />

      <Accordion type="multiple" defaultValue={["node-types", "edge-types", "status", "confidence", "depth"]}>
        {/* Node Types */}
        <AccordionItem value="node-types">
          <AccordionTrigger className="px-2 text-sm">Node Types</AccordionTrigger>
          <AccordionContent className="space-y-2 px-2">
            {ALL_NODE_TYPES.map((t) => (
              <label key={t} className="flex items-center gap-2 text-sm">
                <Checkbox
                  checked={filters.nodeTypes.has(t)}
                  onCheckedChange={() =>
                    onFilterChange("nodeTypes", toggleSetItem(filters.nodeTypes, t))
                  }
                />
                {t}
              </label>
            ))}
          </AccordionContent>
        </AccordionItem>

        {/* Edge Types */}
        <AccordionItem value="edge-types">
          <AccordionTrigger className="px-2 text-sm">Edge Types</AccordionTrigger>
          <AccordionContent className="space-y-2 px-2">
            {ALL_EDGE_TYPES.map((t) => (
              <label key={t} className="flex items-center gap-2 text-sm">
                <Checkbox
                  checked={filters.edgeTypes.has(t)}
                  onCheckedChange={() =>
                    onFilterChange("edgeTypes", toggleSetItem(filters.edgeTypes, t))
                  }
                />
                {t}
              </label>
            ))}
          </AccordionContent>
        </AccordionItem>

        {/* Edge Status */}
        <AccordionItem value="status">
          <AccordionTrigger className="px-2 text-sm">Edge Status</AccordionTrigger>
          <AccordionContent className="space-y-2 px-2">
            {ALL_EDGE_STATUSES.map((s) => (
              <label key={s} className="flex items-center gap-2 text-sm capitalize">
                <Checkbox
                  checked={filters.edgeStatuses.has(s)}
                  onCheckedChange={() =>
                    onFilterChange("edgeStatuses", toggleSetItem(filters.edgeStatuses, s))
                  }
                />
                {s}
              </label>
            ))}
          </AccordionContent>
        </AccordionItem>

        {/* Confidence */}
        <AccordionItem value="confidence">
          <AccordionTrigger className="px-2 text-sm">Confidence</AccordionTrigger>
          <AccordionContent className="space-y-2 px-2">
            {ALL_CONFIDENCES.map((c) => (
              <label key={c} className="flex items-center gap-2 text-sm capitalize">
                <Checkbox
                  checked={filters.confidences.has(c)}
                  onCheckedChange={() =>
                    onFilterChange("confidences", toggleSetItem(filters.confidences, c))
                  }
                />
                {c}
              </label>
            ))}
          </AccordionContent>
        </AccordionItem>

        {/* Depth */}
        <AccordionItem value="depth">
          <AccordionTrigger className="px-2 text-sm">Depth</AccordionTrigger>
          <AccordionContent className="space-y-2 px-2">
            {([1, 2, 3] as const).map((d) => (
              <label key={d} className="flex items-center gap-2 text-sm">
                <input
                  type="radio"
                  name="depth"
                  checked={filters.depth === d}
                  onChange={() => onFilterChange("depth", d)}
                  className="h-4 w-4"
                />
                {d} {d === 1 ? "hop" : "hops"}
              </label>
            ))}
          </AccordionContent>
        </AccordionItem>
      </Accordion>
    </div>
  );
}
```

### 4.10 `src/components/graph/GraphLegend.tsx`

Compact horizontal legend strip rendered below the canvas.

```typescript
import { getNodeColor, getNodeShape, type NodeShape } from "@/lib/graph-transform";
import { ALL_NODE_TYPES, ALL_EDGE_STATUSES } from "@/features/graph/state";
import type { NodeType, EdgeStatus } from "@/types";

// Small SVG shape previews
function ShapeIcon({ shape, color }: { shape: NodeShape; color: string }) {
  return (
    <svg width={14} height={14} viewBox="0 0 14 14" className="inline-block">
      {shape === "circle" && <circle cx={7} cy={7} r={5} fill={color} />}
      {shape === "square" && <rect x={2} y={2} width={10} height={10} fill={color} />}
      {shape === "diamond" && (
        <polygon points="7,1 13,7 7,13 1,7" fill={color} />
      )}
      {shape === "triangle" && (
        <polygon points="7,1 13,12 1,12" fill={color} />
      )}
      {shape === "pentagon" && (
        <polygon points="7,1 13,5 11,12 3,12 1,5" fill={color} />
      )}
      {shape === "hexagon" && (
        <polygon points="4,1 10,1 13,7 10,13 4,13 1,7" fill={color} />
      )}
    </svg>
  );
}

export function GraphLegend() {
  return (
    <div className="flex flex-wrap items-center gap-4 px-3 py-2 text-xs text-muted-foreground">
      {/* Node types */}
      <span className="font-medium text-foreground">Nodes:</span>
      {ALL_NODE_TYPES.map((t) => (
        <span key={t} className="flex items-center gap-1">
          <ShapeIcon shape={getNodeShape(t)} color={getNodeColor(t)} />
          {t}
        </span>
      ))}

      <span className="mx-1 text-border">|</span>

      {/* Edge statuses */}
      <span className="font-medium text-foreground">Edges:</span>
      {ALL_EDGE_STATUSES.map((s) => (
        <span key={s} className="flex items-center gap-1 capitalize">
          <span
            className="inline-block h-0.5 w-4"
            style={{ backgroundColor: getEdgeStatusColor(s) }}
          />
          {s}
        </span>
      ))}

      <span className="mx-1 text-border">|</span>

      {/* Confidence line styles */}
      <span className="font-medium text-foreground">Confidence:</span>
      <span className="flex items-center gap-1">
        <span className="inline-block h-0.5 w-4 bg-muted-foreground" />
        high/medium
      </span>
      <span className="flex items-center gap-1">
        <span className="inline-block h-0.5 w-4 border-t border-dashed border-muted-foreground" />
        low
      </span>
    </div>
  );
}

// Re-export from transform for convenience
function getEdgeStatusColor(status: EdgeStatus): string {
  const colors: Record<EdgeStatus, string> = {
    discovered: "#9ca3af",
    confirmed: "#22c55e",
    rejected: "#ef4444",
  };
  return colors[status] ?? "#9ca3af";
}
```

### 4.11 `src/components/graph/GraphTooltip.tsx`

Custom positioned `<div>` overlay. **Must NOT use shadcn Tooltip** because canvas-rendered
elements have no DOM targets for Radix portals.

```typescript
import type { GraphNode, GraphLink } from "@/types/graph";

// ── Types ────────────────────────────────────────────────────────────────────

export type TooltipTarget =
  | { kind: "node"; node: GraphNode; x: number; y: number }
  | { kind: "link"; link: GraphLink; x: number; y: number }
  | null;

interface GraphTooltipProps {
  target: TooltipTarget;
}

// ── Component ────────────────────────────────────────────────────────────────

export function GraphTooltip({ target }: GraphTooltipProps) {
  if (!target) return null;

  return (
    <div
      className="pointer-events-none absolute z-50 max-w-xs rounded-md border bg-popover px-3 py-2 text-xs text-popover-foreground shadow-md"
      style={{
        left: target.x + 12,
        top: target.y - 8,
      }}
    >
      {target.kind === "node" && (
        <>
          <p className="font-medium">{target.node.name}</p>
          <p className="text-muted-foreground">Type: {target.node.type}</p>
          {target.node.repo_id && (
            <p className="text-muted-foreground">Repo: {target.node.repo_id}</p>
          )}
        </>
      )}
      {target.kind === "link" && (
        <>
          <p className="font-medium">
            {(target.link.source as any)?.name ?? target.link.source} →{" "}
            {(target.link.target as any)?.name ?? target.link.target}
          </p>
          <p className="text-muted-foreground">Type: {target.link.type}</p>
          <p className="text-muted-foreground capitalize">
            Status: {target.link.status}
          </p>
          <p className="text-muted-foreground capitalize">
            Confidence: {target.link.confidence}
          </p>
        </>
      )}
    </div>
  );
}
```

**Important**: After `ForceGraph2D` processes `graphData`, link `source` and `target`
are mutated from string IDs to full node objects. The tooltip must handle both cases
(`string | { name: string; ... }`).

### 4.12 `src/components/graph/GraphToolbar.tsx`

Zoom and control buttons. Receives the `GraphCanvasRef` to call imperative methods.

```typescript
import { ZoomIn, ZoomOut, Maximize2, RotateCcw } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { GraphCanvasRef } from "./GraphCanvas";

interface GraphToolbarProps {
  canvasRef: React.RefObject<GraphCanvasRef | null>;
  onReset: () => void;
}

export function GraphToolbar({ canvasRef, onReset }: GraphToolbarProps) {
  const handleZoomIn = () => {
    canvasRef.current?.zoom(2, 300);
  };

  const handleZoomOut = () => {
    canvasRef.current?.zoom(0.5, 300);
  };

  const handleFit = () => {
    canvasRef.current?.zoomToFit(400, 40);
  };

  return (
    <div className="flex items-center gap-1">
      <Button variant="ghost" size="icon" onClick={handleZoomIn} title="Zoom in">
        <ZoomIn className="h-4 w-4" />
      </Button>
      <Button variant="ghost" size="icon" onClick={handleZoomOut} title="Zoom out">
        <ZoomOut className="h-4 w-4" />
      </Button>
      <Button variant="ghost" size="icon" onClick={handleFit} title="Fit to view">
        <Maximize2 className="h-4 w-4" />
      </Button>
      <Button variant="ghost" size="icon" onClick={onReset} title="Reset graph">
        <RotateCcw className="h-4 w-4" />
      </Button>
    </div>
  );
}
```

### 4.13 `src/pages/graph/GraphPage.tsx` (edit)

Replace the Phase 0 placeholder with the full graph explorer layout.

```typescript
import { useCallback, useRef, useState } from "react";
import { toast } from "sonner";
import { Filter, PanelLeftClose, PanelLeftOpen } from "lucide-react";
import { Button } from "@/components/ui/button";
import { GraphCanvas, type GraphCanvasRef } from "@/components/graph/GraphCanvas";
import { GraphSearch } from "@/components/graph/GraphSearch";
import { GraphFilters } from "@/components/graph/GraphFilters";
import { GraphLegend } from "@/components/graph/GraphLegend";
import { GraphToolbar } from "@/components/graph/GraphToolbar";
import { GraphTooltip, type TooltipTarget } from "@/components/graph/GraphTooltip";
import {
  useNodeSearch,
  useGraphFilters,
  useSubgraph,
  useExpandNode,
  useGraphSelection,
} from "@/features/graph/hooks";
import { transformSubgraph } from "@/lib/graph-transform";
import type { GraphData, GraphNode, GraphLink } from "@/types/graph";
import type { NodeOut } from "@/types";

export function GraphPage() {
  // ── State ──────────────────────────────────────────────────────────────────
  const canvasRef = useRef<GraphCanvasRef>(null);
  const [filtersOpen, setFiltersOpen] = useState(true);
  const [tooltipTarget, setTooltipTarget] = useState<TooltipTarget>(null);
  const [graphData, setGraphData] = useState<GraphData | null>(null);

  const search = useNodeSearch();
  const { filters, queryParams, updateFilter, reset: resetFilters, setFilters } =
    useGraphFilters();
  const subgraph = useSubgraph(filters);
  const { selection, selectNode, selectEdge, clearSelection } = useGraphSelection();
  const { expand, resetExpanded } = useExpandNode(graphData, setGraphData);

  // Sync subgraph query data → local graphData state
  // (local state is needed because expand-on-demand mutates it)
  const prevSubgraphRef = useRef(subgraph.graphData);
  if (subgraph.graphData && subgraph.graphData !== prevSubgraphRef.current) {
    prevSubgraphRef.current = subgraph.graphData;
    setGraphData(subgraph.graphData);
  }

  // ── Handlers ───────────────────────────────────────────────────────────────

  const handleSearchSelect = useCallback(
    (node: NodeOut) => {
      setFilters((prev) => ({ ...prev, rootNodeId: node.id, searchQuery: node.name }));
      search.setRawQuery("");
    },
    [setFilters, search],
  );

  const handleNodeClick = useCallback(
    (node: GraphNode) => {
      selectNode(node.id);
    },
    [selectNode],
  );

  const handleNodeDoubleClick = useCallback(
    (node: GraphNode) => {
      expand(node.id).catch(() => {
        toast.error("Failed to expand node");
      });
    },
    [expand],
  );

  const handleLinkClick = useCallback(
    (link: GraphLink) => {
      selectEdge(link.id);
    },
    [selectEdge],
  );

  const handleNodeHover = useCallback(
    (node: GraphNode | null) => {
      if (node) {
        setTooltipTarget({
          kind: "node",
          node,
          x: (node as any).x ?? 0,
          y: (node as any).y ?? 0,
        });
      } else {
        setTooltipTarget(null);
      }
    },
    [],
  );

  const handleLinkHover = useCallback(
    (link: GraphLink | null) => {
      if (link) {
        const midX =
          (((link.source as any).x ?? 0) + ((link.target as any).x ?? 0)) / 2;
        const midY =
          (((link.source as any).y ?? 0) + ((link.target as any).y ?? 0)) / 2;
        setTooltipTarget({ kind: "link", link, x: midX, y: midY });
      } else {
        setTooltipTarget(null);
      }
    },
    [],
  );

  const handleReset = useCallback(() => {
    resetFilters();
    clearSelection();
    resetExpanded();
    setGraphData(null);
    setTooltipTarget(null);
  }, [resetFilters, clearSelection, resetExpanded]);

  // ── Derived state ──────────────────────────────────────────────────────────

  const hasGraph = graphData !== null && graphData.nodes.length > 0;
  const showEmptySearch = !filters.rootNodeId && !subgraph.isLoading;

  // ── Render ─────────────────────────────────────────────────────────────────

  return (
    <div className="flex h-full flex-col">
      {/* Top bar: search + filter toggle */}
      <div className="flex items-center gap-2 border-b px-4 py-2">
        <div className="flex-1">
          <GraphSearch
            query={search.rawQuery}
            onQueryChange={search.setRawQuery}
            results={search.results}
            isLoading={search.isLoading}
            onSelect={handleSearchSelect}
          />
        </div>
        <Button
          variant="ghost"
          size="icon"
          onClick={() => setFiltersOpen((o) => !o)}
          title={filtersOpen ? "Hide filters" : "Show filters"}
        >
          {filtersOpen ? (
            <PanelLeftClose className="h-4 w-4" />
          ) : (
            <PanelLeftOpen className="h-4 w-4" />
          )}
        </Button>
      </div>

      {/* Main area: sidebar + canvas */}
      <div className="relative flex flex-1 overflow-hidden">
        {/* Filters sidebar */}
        {filtersOpen && (
          <aside className="w-56 shrink-0 overflow-y-auto border-r transition-all duration-200">
            <GraphFilters
              filters={filters}
              onFilterChange={updateFilter}
              onReset={resetFilters}
            />
          </aside>
        )}

        {/* Canvas area */}
        <main className="relative flex-1">
          {showEmptySearch && (
            <div className="flex h-full items-center justify-center text-muted-foreground">
              <div className="text-center">
                <p className="text-lg font-medium">
                  Search for a service to begin exploring
                </p>
                <p className="mt-1 text-sm">
                  Use the search bar above to find a node and view its dependency graph.
                </p>
              </div>
            </div>
          )}

          {subgraph.isLoading && (
            <div className="flex h-full items-center justify-center">
              <p className="text-sm text-muted-foreground">Loading graph…</p>
            </div>
          )}

          {subgraph.isError && (
            <div className="flex h-full items-center justify-center">
              <div className="text-center">
                <p className="text-sm text-destructive">
                  Failed to load graph data.
                </p>
                <Button
                  variant="outline"
                  size="sm"
                  className="mt-2"
                  onClick={() => subgraph.refetch()}
                >
                  Retry
                </Button>
              </div>
            </div>
          )}

          {hasGraph && !subgraph.isLoading && (
            <GraphCanvas
              ref={canvasRef}
              data={graphData}
              onNodeClick={handleNodeClick}
              onNodeDoubleClick={handleNodeDoubleClick}
              onLinkClick={handleLinkClick}
              onNodeHover={handleNodeHover}
              onLinkHover={handleLinkHover}
              selectedNodeId={
                selection?.kind === "node" ? selection.nodeId : null
              }
            />
          )}

          {/* Floating tooltip */}
          <GraphTooltip target={tooltipTarget} />

          {/* Empty subgraph (root selected but no data) */}
          {filters.rootNodeId &&
            !subgraph.isLoading &&
            !subgraph.isError &&
            graphData?.nodes.length === 0 && (
              <div className="flex h-full items-center justify-center text-muted-foreground">
                <p className="text-sm">No graph data for this node.</p>
              </div>
            )}
        </main>
      </div>

      {/* Bottom bar: legend + toolbar */}
      <div className="flex items-center justify-between border-t px-2 py-1">
        <GraphLegend />
        <GraphToolbar canvasRef={canvasRef} onReset={handleReset} />
      </div>
    </div>
  );
}
```

**Layout anatomy** (matches the wireframe from requirements):

```
┌─────────────────────────────────────────────────┐
│ [Search bar (GraphSearch)]   [Filters toggle ☰] │  ← top bar
├────────────┬────────────────────────────────────┤
│            │                                     │
│  Filters   │   GraphCanvas (or empty state)      │  ← main area
│  (sidebar) │   + floating GraphTooltip           │
│            │                                     │
├────────────┴────────────────────────────────────┤
│ [GraphLegend]               [GraphToolbar]       │  ← bottom bar
└─────────────────────────────────────────────────┘
```

---

## 5. Implementation Order

Recommended build sequence within Stream C:

| Step | File(s) | Rationale |
|---|---|---|
| 1 | `src/types/graph.ts` | All other files import these types. Zero dependencies. |
| 2 | `src/hooks/useDebounce.ts` | Simple utility. Skip if already created by cross-cutting. |
| 3 | `src/lib/graph-transform.ts` | Pure functions, no React. Write + unit test immediately. |
| 4 | `src/test/graph-transform.test.ts` | Verify transforms before wiring to UI. |
| 5 | `src/features/graph/state.ts` | Filter defaults and helpers. No React. |
| 6 | `src/features/graph/queries.ts` | TanStack Query option factories. Depends on types + `api.ts`. |
| 7 | `src/features/graph/hooks.ts` | Composition hooks. Depends on queries + state + transform. |
| 8 | `src/components/graph/GraphSearch.tsx` | Self-contained search component. |
| 9 | `src/components/graph/GraphCanvas.tsx` | Core canvas wrapper. Most complex component. |
| 10 | `src/components/graph/GraphFilters.tsx` | Filter sidebar. |
| 11 | `src/components/graph/GraphLegend.tsx` | Static legend strip. |
| 12 | `src/components/graph/GraphTooltip.tsx` | Positioned tooltip overlay. |
| 13 | `src/components/graph/GraphToolbar.tsx` | Zoom/fit/reset buttons. |
| 14 | `src/pages/graph/GraphPage.tsx` | Assemble all components into the page layout. |
| 15 | `src/test/graph.test.tsx` | Integration tests for the full page. |

**Build checkpoint after step 4**: `pnpm web:test -- --run src/test/graph-transform.test.ts`
should pass before proceeding to React components.

---

## 6. Testing Strategy

### 6.1 Unit Tests: `src/test/graph-transform.test.ts`

Pure function tests — no React rendering needed.

| # | Test Name | What it verifies |
|---|---|---|
| 1 | `transformSubgraph converts nodes to GraphNode shape` | `id`, `name`, `type`, `color` fields set correctly |
| 2 | `transformSubgraph renames source_id/target_id to source/target` | **Critical**: link field mapping correct |
| 3 | `transformSubgraph handles empty response` | Returns `{ nodes: [], links: [] }` |
| 4 | `getNodeColor returns correct color for each type` | All 6 node types map to expected hex values |
| 5 | `getNodeColor returns fallback for unknown type` | Returns gray for unrecognised type |
| 6 | `getLinkColor returns correct color for each status` | discovered=gray, confirmed=green, rejected=red |
| 7 | `getNodeShape returns correct shape for each type` | All 6 types map to expected shapes |
| 8 | `mergeGraphData adds new nodes without duplicates` | Existing nodes preserved, new nodes appended |
| 9 | `mergeGraphData adds new links without duplicates` | Existing links preserved, new links appended |
| 10 | `mergeGraphData returns new object reference` | `merged !== existing` (force re-render) |
| 11 | `mergeGraphData with empty addition` | Returns copy with same nodes/links |

**Example test structure:**

```typescript
import { describe, it, expect } from "vitest";
import {
  transformSubgraph,
  mergeGraphData,
  getNodeColor,
  getLinkColor,
  getNodeShape,
} from "@/lib/graph-transform";
import type { SubgraphResponse } from "@/types";

describe("graph-transform", () => {
  const mockSubgraph: SubgraphResponse = {
    nodes: [
      {
        id: "svc:orders",
        type: "Service",
        name: "orders",
        repo_id: "repo-1",
        metadata: {},
        created_at: "2025-01-01T00:00:00Z",
        updated_at: "2025-01-01T00:00:00Z",
      },
    ],
    edges: [
      {
        id: "edge:orders->db:type:USES_DB",
        source_id: "svc:orders",
        target_id: "db:main",
        type: "USES_DB",
        confidence: "high",
        evidence: [],
        status: "confirmed",
        first_seen_scan_id: null,
        last_seen_scan_id: null,
        curation_note: null,
        curated_by: null,
        curated_at: null,
        metadata: {},
        created_at: "2025-01-01T00:00:00Z",
        updated_at: "2025-01-01T00:00:00Z",
      },
    ],
  };

  it("transformSubgraph converts nodes to GraphNode shape", () => {
    const result = transformSubgraph(mockSubgraph);
    expect(result.nodes).toHaveLength(1);
    expect(result.nodes[0]).toMatchObject({
      id: "svc:orders",
      name: "orders",
      type: "Service",
    });
    expect(result.nodes[0].color).toBeDefined();
  });

  it("transformSubgraph renames source_id/target_id to source/target", () => {
    const result = transformSubgraph(mockSubgraph);
    expect(result.links).toHaveLength(1);
    expect(result.links[0].source).toBe("svc:orders");
    expect(result.links[0].target).toBe("db:main");
    expect(result.links[0]).not.toHaveProperty("source_id");
    expect(result.links[0]).not.toHaveProperty("target_id");
  });

  // … remaining tests follow same pattern
});
```

### 6.2 Integration Tests: `src/test/graph.test.tsx`

Component tests using `@testing-library/react` + MSW (or manual mocking).

| # | Test Name | What it verifies |
|---|---|---|
| 1 | `renders search prompt on initial load` | No canvas, search bar visible, empty state text |
| 2 | `searches for nodes with debounced input` | Type text, wait 300ms, verify API call with `q` param |
| 3 | `renders graph after selecting search result` | Select node → subgraph fetched → canvas mounted |
| 4 | `filters by node type` | Uncheck a type → re-fetch with `node_types` param |
| 5 | `filters by edge status` | Change status filter → re-fetch with `status` param |
| 6 | `changes depth` | Select depth 2 → re-fetch with `depth=2` |
| 7 | `shows node tooltip on hover` | Simulate node hover callback → tooltip div appears |
| 8 | `selects node on click` | Click node → selection state updated |
| 9 | `selects edge on click` | Click link → selection state updated |
| 10 | `expands node on double-click` | Double-click → neighbors fetched → merged |
| 11 | `shows legend with correct colors` | Legend renders all node types and edge statuses |
| 12 | `resets filters to defaults` | Click reset → all filters return to defaults |
| 13 | `handles empty subgraph` | Mock empty response → shows "No graph data" message |
| 14 | `shows error state on fetch failure` | Mock 500 → shows error + retry button |
| 15 | `toggles filter sidebar` | Click toggle → sidebar hidden/shown |
| 16 | `zoom controls call canvas ref methods` | Click zoom in/out/fit → verify ref methods called |

**Mocking strategy:**

- Mock `@/lib/api` module to intercept API calls.
- For `ForceGraph2D`, mock the module to render a simple `<canvas>` element and
  expose callback props as testable hooks. Full canvas rendering is not testable
  in jsdom.
- Use `vi.useFakeTimers()` for debounce tests.

```typescript
// Example mock for ForceGraph2D
vi.mock("react-force-graph-2d", () => ({
  default: vi.fn(({ onNodeClick, onLinkClick, graphData, ...props }) => (
    <canvas data-testid="force-graph" />
  )),
}));
```

---

## 7. Error Handling

| Scenario | UX Response | Implementation |
|---|---|---|
| Search returns no results | "No nodes found" in Command palette | `<CommandEmpty>` component |
| Search API fails | Toast: "Search failed" | `useNodeSearch` checks `isError` |
| Subgraph fetch fails | Error state with "Retry" button in canvas area | `subgraph.isError` + `subgraph.refetch()` |
| Neighbors fetch fails (expand) | Toast: "Failed to expand node" | `catch` in `handleNodeDoubleClick` |
| Node 404 | Toast: "Node not found" | Handle in subgraph query error |
| Canvas render error | Error boundary with "Reset graph" button | Wrap `<GraphCanvas>` in `<ErrorBoundary>` |
| Network timeout | Generic toast: "Request timed out" | Global error handler in `api.ts` |
| Graph too large (200+ nodes) | Warning toast: "Large graph — consider resetting" | Check `graphData.nodes.length` after merge |

### Error Boundary

Wrap the canvas area with a React error boundary to catch render crashes:

```typescript
import { Component, type ReactNode } from "react";
import { Button } from "@/components/ui/button";

interface Props {
  children: ReactNode;
  onReset: () => void;
}

interface State {
  hasError: boolean;
}

export class GraphErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false };

  static getDerivedStateFromError(): State {
    return { hasError: true };
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="flex h-full items-center justify-center">
          <div className="text-center">
            <p className="text-sm text-destructive">
              Something went wrong rendering the graph.
            </p>
            <Button
              variant="outline"
              size="sm"
              className="mt-2"
              onClick={() => {
                this.setState({ hasError: false });
                this.props.onReset();
              }}
            >
              Reset Graph
            </Button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
```

---

## 8. Cross-Stream Contract: GraphSelection

Stream D (Panels & Export) depends on the selection state managed by Stream C.
The contract is intentionally minimal so the two streams can develop in parallel.

**Type** (exported from `src/types/graph.ts`):

```typescript
export type GraphSelection =
  | { kind: "node"; nodeId: string }
  | { kind: "edge"; edgeId: string }
  | null;
```

**Hook** (exported from `src/features/graph/hooks.ts`):

```typescript
export function useGraphSelection(): {
  selection: GraphSelection;
  setSelection: (s: GraphSelection) => void;
  selectNode: (nodeId: string) => void;
  selectEdge: (edgeId: string) => void;
  clearSelection: () => void;
};
```

**Integration point** in `GraphPage.tsx`: the `selection` value and `clearSelection`
callback are passed to Stream D's panel components as props. Stream D does not import
from Stream C's internal modules — only from the shared types and the hook return.

When Stream D is ready, the GraphPage render adds:

```typescript
{/* Added by Stream D — not part of Stream C implementation */}
<NodeDetailPanel
  nodeId={selection?.kind === "node" ? selection.nodeId : null}
  onClose={clearSelection}
/>
<EdgeDetailPanel
  edgeId={selection?.kind === "edge" ? selection.edgeId : null}
  onClose={clearSelection}
/>
```

---

## 9. Gotchas & Pitfalls Register

| # | Issue | Severity | Mitigation |
|---|---|---|---|
| 1 | `react-force-graph-2d` renders on `<canvas>` — no DOM nodes for graph elements | **Critical** | All interactions via callback props (`onNodeClick`, `onLinkClick`, etc.). Custom tooltip via absolutely positioned `<div>`. Never try `document.querySelector` for graph nodes. |
| 2 | `ForceGraph2D` expects `links` array (not `edges`) with `source`/`target` (not `source_id`/`target_id`) | **Critical** | `transformSubgraph` must rename `edges` → `links`, `source_id` → `source`, `target_id` → `target`. Unit-tested in step 4. |
| 3 | `graphData` object reference must change for ForceGraph2D to re-render | **High** | Always create new `{ nodes: [...], links: [...] }` objects. Never mutate in place. `mergeGraphData` returns new object. |
| 4 | `ForceGraph2D` auto-simulates physics on data change — can be jarring | **Medium** | Use `cooldownTime={200}` to limit simulation. Call `zoomToFit` after a short delay for smooth transition. |
| 5 | Tooltip positioning needs screen-space coords, not graph-space | **High** | Use `node.x` / `node.y` from callback (already screen-projected by the library during the render cycle). For links, compute midpoint of source/target screen coords. |
| 6 | After ForceGraph2D processes data, `link.source` and `link.target` are mutated from string IDs to full node objects | **High** | Tooltip and any code accessing link source/target must handle both `string` and `{ id, name, ... }` shapes. Use `(link.source as any)?.name ?? link.source`. |
| 7 | Large graphs (200+ nodes) may lag on canvas | **Medium** | Limit initial fetch to `depth=1`. Expand-on-demand adds nodes incrementally. Warn user via toast when node count exceeds 200. |
| 8 | `Command` component has built-in client-side filtering | **Medium** | Set `shouldFilter={false}` since filtering is server-side via the `q` query parameter. |
| 9 | Filter checkboxes default state must match user expectation | **Medium** | Node types + edge types: all checked. Edge status: `discovered` + `confirmed` checked, `rejected` unchecked. This matches the "show me the real architecture" intent. |
| 10 | `ForceGraph2D` `width`/`height` must be explicit numbers, not CSS | **High** | Use `ResizeObserver` on the container div. Update `dimensions` state. Pass `width={dimensions.width}` and `height={dimensions.height}` as number props. |
| 11 | Expand-on-demand can grow the graph unboundedly | **Medium** | Track expanded node IDs in a `Set` to prevent re-fetching. Show warning toast at 200+ nodes. Provide "Reset" button in toolbar. |
| 12 | `useDebounce` initial render emits stale value | **Low** | Not an issue — the initial empty string correctly causes `enabled: false` in `nodeSearchOptions`, so no request fires. |
| 13 | Double-click vs single-click disambiguation on canvas | **Medium** | Use a 300ms timer in `handleNodeClick` to distinguish single from double. Double-click triggers expand; single-click triggers selection. |
| 14 | `types/index.ts` `EdgeType` has `DEPENDS_ON` instead of `CONTAINS` | **Medium** | Cross-cutting task must update the enum to match backend canonical values before Stream C starts. Verify during prerequisite check. |

---

## 10. Key Technical Decisions

| Decision | Rationale |
|---|---|
| Search-first UX (no auto-loaded graph) | Avoids loading potentially thousands of nodes on page load. User intent determines scope. |
| Local `useState` for `graphData` instead of only TanStack Query cache | Expand-on-demand merges neighbour data into existing graph. This is a client-side accumulation pattern that doesn't map cleanly to a single query cache entry. |
| `GraphSelection` as a simple discriminated union | Minimal contract between Streams C and D. Easy to extend later (e.g., multi-select). |
| Custom `nodeCanvasObject` instead of `nodeAutoColorBy` | Need distinct shapes per type (not just colours). Shapes improve accessibility for colour-blind users. |
| Separate `types/graph.ts` from `types/index.ts` | Force-graph types are frontend-only; API mirror types are shared. Keeps concerns separated. |
| `shouldFilter={false}` on Command | Server-side search is authoritative (searches aliases, metadata). Client-side filter would be stale and misleading. |
| `ResizeObserver` for canvas sizing | ForceGraph2D requires explicit pixel dimensions. CSS `100%` does not work. Observer handles sidebar collapse, window resize, and panel open/close. |
| Toast for expand errors, inline for query errors | Expand is a secondary action (double-click) — toast is less intrusive. Subgraph load is the primary action — inline error with retry is more discoverable. |
| `cooldownTime={200}` | Balances physics stabilisation (nodes find good positions) against animation jank. Lower values = less animation, higher = smoother but slower. |
| No URL-persisted filters (yet) | Simplifies initial implementation. Can be added later by syncing `GraphFilterState` to `URLSearchParams`. |
