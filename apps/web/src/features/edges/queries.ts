import { queryOptions } from "@tanstack/react-query";
import { client } from "@/lib/api-client";
import { ApiError } from "@/lib/api-error";

export const edgeKeys = {
  all: ["edges"] as const,
  details: () => [...edgeKeys.all, "detail"] as const,
  detail: (id: string) => [...edgeKeys.details(), id] as const,
};

export const edgeDetailOptions = (edgeId: string) =>
  queryOptions({
    queryKey: edgeKeys.detail(edgeId),
    queryFn: async () => {
      const { data, error, response } = await client.GET("/api/v1/edges/{edge_id}", {
        params: { path: { edge_id: edgeId } },
      });
      if (error) {
        throw new ApiError(response.status, (error as { detail?: string })?.detail ?? response.statusText, error);
      }
      return data;
    },
    enabled: !!edgeId,
    staleTime: 5 * 60 * 1000,
  });
