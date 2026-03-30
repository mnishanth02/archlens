import { queryOptions } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { NodeDetail, NeighborResponse } from "@/types";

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
    queryFn: () => api.get<NodeDetail>(`/api/v1/nodes/${nodeId}`),
    enabled: !!nodeId,
    staleTime: 5 * 60 * 1000,
  });

export const nodeNeighborsOptions = (
  nodeId: string,
  params?: Record<string, string>,
) =>
  queryOptions({
    queryKey: nodeKeys.neighbors(nodeId, params),
    queryFn: () =>
      api.get<NeighborResponse>(`/api/v1/nodes/${nodeId}/neighbors`, params),
    enabled: !!nodeId,
    staleTime: 5 * 60 * 1000,
  });
