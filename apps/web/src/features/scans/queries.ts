import { queryOptions, keepPreviousData } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { Paginated, ScanSummary, ScanDetail, ScanRepoStatusItem } from "@/types";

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
    queryFn: () =>
      api.get<Paginated<ScanSummary>>("/api/v1/scans", {
        page: String(filters.page),
        page_size: String(filters.pageSize),
        ...(filters.status ? { status: filters.status } : {}),
      }),
    placeholderData: keepPreviousData,
  });

export const scanDetailQuery = (id: string) =>
  queryOptions({
    queryKey: scanKeys.detail(id),
    queryFn: () => api.get<ScanDetail>(`/api/v1/scans/${id}`),
    enabled: !!id,
  });

export const scanReposQuery = (scanId: string, params: Record<string, string>) =>
  queryOptions({
    queryKey: scanKeys.repoList(scanId, params),
    queryFn: () =>
      api.get<Paginated<ScanRepoStatusItem>>(`/api/v1/scans/${scanId}/repos`, params),
    enabled: !!scanId,
  });
