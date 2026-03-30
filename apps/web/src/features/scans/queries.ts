import { queryOptions, keepPreviousData } from "@tanstack/react-query";
import { client } from "@/lib/api-client";
import { ApiError } from "@/lib/api-error";

export interface ScanFilters {
  page: number;
  pageSize: number;
  status?: string;
}

export const scanKeys = {
  all: ["scans"] as const,
  lists: () => [...scanKeys.all, "list"] as const,
  list: (filters: ScanFilters) => [...scanKeys.all, "list", filters] as const,
  details: () => [...scanKeys.all, "detail"] as const,
  detail: (id: string) => [...scanKeys.all, "detail", id] as const,
  repos: (scanId: string) => [...scanKeys.all, "detail", scanId, "repos"] as const,
  repoList: (scanId: string, params: Record<string, string>) =>
    [...scanKeys.repos(scanId), params] as const,
};

export const scanListQuery = (filters: ScanFilters) =>
  queryOptions({
    queryKey: scanKeys.list(filters),
    queryFn: async () => {
      const { data, error, response } = await client.GET("/api/v1/scans", {
        params: {
          query: {
            page: filters.page,
            page_size: filters.pageSize,
            status: filters.status || undefined,
          },
        },
      });
      if (error) {
        throw new ApiError(response.status, (error as { detail?: string })?.detail ?? response.statusText, error);
      }
      return data;
    },
    placeholderData: keepPreviousData,
  });

export const scanDetailQuery = (id: string) =>
  queryOptions({
    queryKey: scanKeys.detail(id),
    queryFn: async () => {
      const { data, error, response } = await client.GET("/api/v1/scans/{scan_id}", {
        params: { path: { scan_id: id } },
      });
      if (error) {
        throw new ApiError(response.status, (error as { detail?: string })?.detail ?? response.statusText, error);
      }
      return data;
    },
    enabled: !!id,
  });

export const scanReposQuery = (scanId: string, params: Record<string, string>) =>
  queryOptions({
    queryKey: scanKeys.repoList(scanId, params),
    queryFn: async () => {
      const { data, error, response } = await client.GET("/api/v1/scans/{scan_id}/repos", {
        params: {
          path: { scan_id: scanId },
          query: {
            page: params.page ? Number(params.page) : undefined,
            page_size: params.page_size ? Number(params.page_size) : undefined,
            status: params.status || undefined,
          },
        },
      });
      if (error) {
        throw new ApiError(response.status, (error as { detail?: string })?.detail ?? response.statusText, error);
      }
      return data;
    },
    enabled: !!scanId,
  });
