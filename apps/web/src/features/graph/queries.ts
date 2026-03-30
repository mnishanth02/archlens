import { queryOptions } from "@tanstack/react-query";
import { client } from "@/lib/api-client";
import { ApiError } from "@/lib/api-error";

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
    queryFn: async () => {
      const { data, error, response } = await client.GET("/api/v1/graph", {
        params: {
          query: {
            root_node_id: params.root_node_id || undefined,
            depth: params.depth ? Number(params.depth) : undefined,
            node_types: params.node_types || undefined,
            edge_types: params.edge_types || undefined,
            status: params.status || undefined,
            confidence: params.confidence || undefined,
            repo_id: params.repo_id || undefined,
            scan_id: params.scan_id || undefined,
            q: params.q || undefined,
          },
        },
      });
      if (error) {
        throw new ApiError(response.status, (error as { detail?: string })?.detail ?? response.statusText, error);
      }
      return data;
    },
    enabled: !!(params.root_node_id || params.q),
    staleTime: 30_000,
  });

export const nodeSearchOptions = (q: string) =>
  queryOptions({
    queryKey: graphKeys.nodeSearch(q),
    queryFn: async () => {
      const { data, error, response } = await client.GET("/api/v1/nodes", {
        params: { query: { q, page: 1, page_size: 10 } },
      });
      if (error) {
        throw new ApiError(response.status, (error as { detail?: string })?.detail ?? response.statusText, error);
      }
      return data;
    },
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
    queryFn: async () => {
      const { data, error, response } = await client.GET("/api/v1/nodes/{node_id}/neighbors", {
        params: {
          path: { node_id: nodeId },
          query: {
            direction: opts.direction || undefined,
            depth: opts.depth ? Number(opts.depth) : undefined,
            edge_types: opts.edge_types || undefined,
          },
        },
      });
      if (error) {
        throw new ApiError(response.status, (error as { detail?: string })?.detail ?? response.statusText, error);
      }
      return data;
    },
    enabled: !!nodeId,
  });
