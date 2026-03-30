import { queryOptions } from "@tanstack/react-query";
import { client } from "@/lib/api-client";
import { ApiError } from "@/lib/api-error";

export const nodeKeys = {
  all: ["nodes"] as const,
  details: () => [...nodeKeys.all, "detail"] as const,
  detail: (id: string) => [...nodeKeys.details(), id] as const,
  neighbors: (id: string, params?: Record<string, string>) =>
    [...nodeKeys.detail(id), "neighbors", params] as const,
};

export const nodeDetailOptions = (nodeId: string) =>
  queryOptions({
    queryKey: nodeKeys.detail(nodeId),
    queryFn: async () => {
      const { data, error, response } = await client.GET("/api/v1/nodes/{node_id}", {
        params: { path: { node_id: nodeId } },
      });
      if (error) {
        throw new ApiError(response.status, (error as { detail?: string })?.detail ?? response.statusText, error);
      }
      return data;
    },
    enabled: !!nodeId,
    staleTime: 5 * 60 * 1000,
  });

export const nodeNeighborsOptions = (
  nodeId: string,
  params?: Record<string, string>,
) =>
  queryOptions({
    queryKey: nodeKeys.neighbors(nodeId, params),
    queryFn: async () => {
      const { data, error, response } = await client.GET("/api/v1/nodes/{node_id}/neighbors", {
        params: {
          path: { node_id: nodeId },
          query: {
            direction: params?.direction || undefined,
            depth: params?.depth ? Number(params.depth) : undefined,
            edge_types: params?.edge_types || undefined,
          },
        },
      });
      if (error) {
        throw new ApiError(response.status, (error as { detail?: string })?.detail ?? response.statusText, error);
      }
      return data;
    },
    enabled: !!nodeId,
    staleTime: 5 * 60 * 1000,
  });
