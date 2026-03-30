import { queryOptions } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { EdgeDetail } from "@/types";

export const edgeKeys = {
  all: ["edges"] as const,
  details: () => [...edgeKeys.all, "detail"] as const,
  detail: (id: string) => [...edgeKeys.details(), id] as const,
};

export const edgeDetailOptions = (edgeId: string) =>
  queryOptions({
    queryKey: edgeKeys.detail(edgeId),
    queryFn: () => api.get<EdgeDetail>(`/api/v1/edges/${edgeId}`),
    enabled: !!edgeId,
    staleTime: 5 * 60 * 1000,
  });
