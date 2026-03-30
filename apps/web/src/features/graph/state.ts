import type {
  NodeType,
  EdgeType,
  EdgeStatus,
  Confidence,
} from "@/types";
import type { GraphFilterState } from "@/types/graph";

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

export const ALL_EDGE_STATUSES: EdgeStatus[] = [
  "discovered",
  "confirmed",
  "rejected",
];

export const ALL_CONFIDENCES: Confidence[] = ["high", "medium", "low"];

export const DEFAULT_EDGE_STATUSES: EdgeStatus[] = [
  "discovered",
  "confirmed",
];

export function defaultFilters(): GraphFilterState {
  return {
    rootNodeId: null,
    depth: 2,
    nodeTypes: new Set(ALL_NODE_TYPES),
    edgeTypes: new Set(ALL_EDGE_TYPES),
    edgeStatuses: new Set<EdgeStatus>(DEFAULT_EDGE_STATUSES),
    confidences: new Set(ALL_CONFIDENCES),
    repoId: null,
    scanId: null,
    searchQuery: "",
  };
}

/**
 * Toggle an item in a Set. Prevents removing the last item to avoid
 * the "empty set → omitted param → no filter" ambiguity (errata E3).
 */
export function toggleSetItem<T>(set: Set<T>, item: T): Set<T> {
  const next = new Set(set);
  if (next.has(item)) {
    // Prevent deselecting the last item — empty set is ambiguous
    if (next.size <= 1) return set;
    next.delete(item);
  } else {
    next.add(item);
  }
  return next;
}

/**
 * Convert GraphFilterState to query params for the API.
 * CRITICAL (errata E3): Serialize partial multi-select filters as comma-separated values.
 * Omit parameter only when ALL values are selected (means "no filter").
 */
export function filtersToQueryParams(
  filters: GraphFilterState,
): Record<string, string> {
  const params: Record<string, string> = {};

  if (filters.rootNodeId) params.root_node_id = filters.rootNodeId;
  params.depth = String(filters.depth);

  // Node types — omit when all selected
  if (
    filters.nodeTypes.size > 0 &&
    filters.nodeTypes.size < ALL_NODE_TYPES.length
  ) {
    params.node_types = [...filters.nodeTypes].join(",");
  }

  // Edge types — omit when all selected
  if (
    filters.edgeTypes.size > 0 &&
    filters.edgeTypes.size < ALL_EDGE_TYPES.length
  ) {
    params.edge_types = [...filters.edgeTypes].join(",");
  }

  // Edge statuses — CRITICAL: omit only when ALL selected
  if (
    filters.edgeStatuses.size > 0 &&
    filters.edgeStatuses.size < ALL_EDGE_STATUSES.length
  ) {
    params.status = [...filters.edgeStatuses].join(",");
  }

  // Confidences — same pattern
  if (
    filters.confidences.size > 0 &&
    filters.confidences.size < ALL_CONFIDENCES.length
  ) {
    params.confidence = [...filters.confidences].join(",");
  }

  if (filters.repoId) params.repo_id = filters.repoId;
  if (filters.scanId) params.scan_id = filters.scanId;
  if (filters.searchQuery) params.q = filters.searchQuery;

  return params;
}
