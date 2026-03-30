import { useState, useCallback, useEffect } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useDebounce } from "@/hooks/useDebounce";
import {
  subgraphOptions,
  nodeSearchOptions,
  neighborOptions,
} from "./queries";
import {
  defaultFilters,
  filtersToQueryParams,
  ALL_EDGE_TYPES,
  ALL_EDGE_STATUSES,
  ALL_CONFIDENCES,
} from "./state";
import { transformSubgraph, mergeGraphData } from "@/lib/graph-transform";
import type {
  GraphFilterState,
  GraphData,
  GraphSelection,
} from "@/types/graph";
import { toast } from "sonner";

export function useNodeSearch() {
  const [rawQuery, setRawQuery] = useState("");
  const debouncedQuery = useDebounce(rawQuery, 300);
  const { data, isLoading, isError } = useQuery(
    nodeSearchOptions(debouncedQuery),
  );

  return {
    rawQuery,
    setRawQuery,
    debouncedQuery,
    results: data?.items ?? [],
    isLoading,
    isError,
  };
}

export function useGraphFilters() {
  const [filters, setFilters] = useState<GraphFilterState>(defaultFilters);

  const queryParams = filtersToQueryParams(filters);

  const updateFilter = useCallback(
    <K extends keyof GraphFilterState>(
      key: K,
      value: GraphFilterState[K],
    ) => {
      setFilters((prev) => ({ ...prev, [key]: value }));
    },
    [],
  );

  const reset = useCallback(() => setFilters(defaultFilters()), []);

  return { filters, queryParams, updateFilter, reset, setFilters };
}

export function useSubgraph(queryParams: Record<string, string>) {
  const query = useQuery(subgraphOptions(queryParams));
  const [graphData, setGraphData] = useState<GraphData>({
    nodes: [],
    links: [],
  });

  // ERRATA E6: Move subgraph-to-state synchronization into useEffect
  useEffect(() => {
    if (query.data) {
      setGraphData(transformSubgraph(query.data));
    }
  }, [query.data]);

  // Functional updater for concurrent-safe expansion merges
  const updateGraphData = useCallback(
    (updater: (prev: GraphData) => GraphData) => {
      setGraphData(updater);
    },
    [],
  );

  return {
    graphData,
    setGraphData,
    updateGraphData,
    isLoading: query.isLoading,
    isError: query.isError,
    error: query.error,
    refetch: query.refetch,
  };
}

export function useExpandNode(
  setGraphData: (updater: (prev: GraphData) => GraphData) => void,
  filters: GraphFilterState,
) {
  const queryClient = useQueryClient();
  const [expandedIds, setExpandedIds] = useState<Set<string>>(new Set());
  const [isExpanding, setIsExpanding] = useState(false);

  const expand = useCallback(
    async (nodeId: string) => {
      if (expandedIds.has(nodeId)) return;
      setIsExpanding(true);

      try {
        // ERRATA E13: Use queryClient.fetchQuery instead of calling queryFn directly
        // ERRATA E11: Pass current filter values to neighbor expansion
        const filterOpts: Record<string, string> = {};
        if (
          filters.edgeTypes.size > 0 &&
          filters.edgeTypes.size < ALL_EDGE_TYPES.length
        ) {
          filterOpts.edge_types = [...filters.edgeTypes].join(",");
        }
        if (
          filters.edgeStatuses.size > 0 &&
          filters.edgeStatuses.size < ALL_EDGE_STATUSES.length
        ) {
          filterOpts.status = [...filters.edgeStatuses].join(",");
        }
        if (
          filters.confidences.size > 0 &&
          filters.confidences.size < ALL_CONFIDENCES.length
        ) {
          filterOpts.confidence = [...filters.confidences].join(",");
        }

        const neighborData = await queryClient.fetchQuery(
          neighborOptions(nodeId, {
            depth: "1",
            ...filterOpts,
          }),
        );

        const addition = transformSubgraph({
          nodes: neighborData.nodes,
          edges: neighborData.edges,
        });

        // Client-side post-filter: backend /neighbors ignores status & confidence
        // so we must filter links that don't match active filters before merging.
        const filteredLinks = addition.links.filter((link) => {
          const statusOk =
            filters.edgeStatuses.size === 0 ||
            filters.edgeStatuses.size === ALL_EDGE_STATUSES.length ||
            filters.edgeStatuses.has(link.status);
          const confOk =
            filters.confidences.size === 0 ||
            filters.confidences.size === ALL_CONFIDENCES.length ||
            filters.confidences.has(link.confidence);
          return statusOk && confOk;
        });
        const reachableNodeIds = new Set<string>();
        for (const l of filteredLinks) {
          reachableNodeIds.add(l.source as string);
          reachableNodeIds.add(l.target as string);
        }
        // Keep nodes that are either in existing graph or reachable via filtered edges
        const filteredAddition: GraphData = {
          nodes: addition.nodes.filter((n) => reachableNodeIds.has(n.id)),
          links: filteredLinks,
        };

        // FIX: Use functional updater to avoid stale closure race condition
        setGraphData((prev) => {
          const merged = mergeGraphData(prev, filteredAddition);
          if (merged.nodes.length > 200) {
            toast.warning(
              "Graph is getting large (200+ nodes). Consider narrowing filters.",
            );
          }
          return merged;
        });
        setExpandedIds((prev) => new Set([...prev, nodeId]));
      } catch {
        toast.error("Failed to expand node");
      } finally {
        setIsExpanding(false);
      }
    },
    [expandedIds, queryClient, setGraphData, filters],
  );

  const resetExpanded = useCallback(() => setExpandedIds(new Set()), []);

  return {
    expand,
    isExpanded: (id: string) => expandedIds.has(id),
    resetExpanded,
    isExpanding,
  };
}

export function useGraphSelection() {
  const [selection, setSelection] = useState<GraphSelection>(null);

  const selectNode = useCallback(
    (nodeId: string) => setSelection({ kind: "node", nodeId }),
    [],
  );
  const selectEdge = useCallback(
    (edgeId: string) => setSelection({ kind: "edge", edgeId }),
    [],
  );
  const clearSelection = useCallback(() => setSelection(null), []);

  return {
    selection,
    setSelection,
    selectNode,
    selectEdge,
    clearSelection,
  };
}
