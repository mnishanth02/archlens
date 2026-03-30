import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { toast } from "sonner";
import { scanKeys } from "./queries";
import type { ScanDetail, ScanCreateRequest, RetryRequest } from "@/types";

export function useCreateScan() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: ScanCreateRequest) =>
      api.post<ScanDetail>("/api/v1/scans", body),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: scanKeys.lists() });
      toast.success("Scan created successfully");
    },
    onError: (error) => {
      const message = error instanceof ApiError ? error.detail : "Failed to create scan";
      toast.error(message);
    },
  });
}

export function useRetryScan() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (scanId: string) =>
      api.post<ScanDetail>(`/api/v1/scans/${scanId}/retry`, {
        mode: "failed_only",
      } satisfies RetryRequest),
    onSuccess: (_data, scanId) => {
      queryClient.invalidateQueries({ queryKey: scanKeys.detail(scanId) });
      queryClient.invalidateQueries({ queryKey: scanKeys.repos(scanId) });
      queryClient.invalidateQueries({ queryKey: scanKeys.lists() });
      toast.success("Retry started for failed repositories");
    },
    onError: (error) => {
      const message = error instanceof ApiError ? error.detail : "Failed to retry scan";
      toast.error(message);
    },
  });
}
