import { useQuery } from "@tanstack/react-query";
import { scanListQuery, scanDetailQuery, scanReposQuery } from "./queries";
import type { ScanFilters } from "./queries";

export function useScanList(filters: ScanFilters) {
  return useQuery(scanListQuery(filters));
}

export function useScanDetail(id: string) {
  return useQuery(scanDetailQuery(id));
}

export function useScanRepoStatuses(scanId: string, params: Record<string, string>) {
  return useQuery(scanReposQuery(scanId, params));
}

export { useCreateScan, useRetryScan } from "./mutations";
