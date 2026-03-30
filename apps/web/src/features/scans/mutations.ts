import { useMutation, useQueryClient } from "@tanstack/react-query";
import { client } from "@/lib/api-client";
import { ApiError } from "@/lib/api-error";
import { toast } from "sonner";
import { scanKeys } from "./queries";
import type { ScanCreateRequest } from "@/types";

export function useCreateScan() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: ScanCreateRequest) => {
      const { data, error, response } = await client.POST("/api/v1/scans", {
        // cast needed: ScanOptions has optional booleans but schema requires them
        body: body as never,
      });
      if (error) {
        throw new ApiError(response.status, (error as { detail?: string })?.detail ?? response.statusText, error);
      }
      return data;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: scanKeys.lists() });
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
    mutationFn: async (scanId: string) => {
      const { data, error, response } = await client.POST("/api/v1/scans/{scan_id}/retry", {
        params: { path: { scan_id: scanId } },
        body: { mode: "failed_only" },
      });
      if (error) {
        throw new ApiError(response.status, (error as { detail?: string })?.detail ?? response.statusText, error);
      }
      return data;
    },
    onSuccess: (_data, scanId) => {
      void queryClient.invalidateQueries({ queryKey: scanKeys.detail(scanId) });
      void queryClient.invalidateQueries({ queryKey: scanKeys.repos(scanId) });
      void queryClient.invalidateQueries({ queryKey: scanKeys.lists() });
      toast.success("Retry started for failed repositories");
    },
    onError: (error) => {
      const message = error instanceof ApiError ? error.detail : "Failed to retry scan";
      toast.error(message);
    },
  });
}
