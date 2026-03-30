import { queryOptions } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type {
  Paginated,
  NodeOut,
  SubgraphResponse,
  NeighborResponse,
} from "@/types";

export interface GraphQueryParams {
  root_node_id?: string;
  depth?: string;
  node_types?: string;
  edge_types?: string;
  status?: string;
  confidence?: string;
  repo_id?: string;
  scan_id?: string;
  q?: string;
}

export const graphKeys = {
  all: ["graph"] as const,
  subgraph: (params: GraphQueryParams) =>
    [...graphKeys.all, "subgraph", params] as const,
  nodeSearch: (q: string) =>
    [...graphKeys.all, "nodes", "search", q] as const,
  neighbors: (id: string, opts: Record<string, string>) =>
    [...graphKeys.all, "nodes", id, "neighbors", opts] as const,
};

export const subgraphOptions = (params: GraphQueryParams) =>
  queryOptions({
    queryKey: graphKeys.subgraph(params),
    queryFn: () => {
      const queryParams: Record<string, string> = {};
      Object.entries(params).forEach(([k, v]) => {
        if (v !== undefined && v !== "") queryParams[k] = v;
      });
      return api.get<SubgraphResponse>("/api/v1/graph", queryParams);
    },
    enabled: !!(params.root_node_id || params.q),
    staleTime: 30_000,
  });

export const nodeSearchOptions = (q: string) =>
  queryOptions({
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

export const neighborOptions = (
  nodeId: string,
  opts: {
    direction?: string;
    depth?: string;
    edge_types?: string;
    status?: string;
    confidence?: string;
  } = {},
) =>
  queryOptions({
    queryKey: graphKeys.neighbors(
      nodeId,
      opts as Record<string, string>,
    ),
    queryFn: () => {
      const params: Record<string, string> = {};
      Object.entries(opts).forEach(([k, v]) => {
        if (v !== undefined && v !== "") params[k] = v;
      });
      return api.get<NeighborResponse>(
        `/api/v1/nodes/${nodeId}/neighbors`,
        params,
      );
    },
    enabled: !!nodeId,
  });
