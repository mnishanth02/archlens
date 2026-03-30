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

  return {
    graphData,
    setGraphData,
    isLoading: query.isLoading,
    isError: query.isError,
    error: query.error,
    refetch: query.refetch,
  };
}

export function useExpandNode(
  currentData: GraphData,
  setGraphData: (data: GraphData) => void,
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
        if (filters.edgeTypes.size > 0 && filters.edgeTypes.size < 6) {
          filterOpts.edge_types = [...filters.edgeTypes].join(",");
        }
        if (filters.edgeStatuses.size > 0 && filters.edgeStatuses.size < 3) {
          filterOpts.status = [...filters.edgeStatuses].join(",");
        }
        if (filters.confidences.size > 0 && filters.confidences.size < 3) {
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
        const merged = mergeGraphData(currentData, addition);

        if (merged.nodes.length > 200) {
          toast.warning(
            "Graph is getting large (200+ nodes). Consider narrowing filters.",
          );
        }

        setGraphData(merged);
        setExpandedIds((prev) => new Set([...prev, nodeId]));
      } catch {
        toast.error("Failed to expand node");
      } finally {
        setIsExpanding(false);
      }
    },
    [currentData, expandedIds, queryClient, setGraphData, filters],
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
