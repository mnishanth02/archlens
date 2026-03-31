import { useMutation, useQueryClient } from "@tanstack/react-query";
import type { paths } from "@archlens/api-client";
import { client } from "@/lib/api-client";
import { ApiError } from "@/lib/api-error";
import { toast } from "sonner";
import { scanKeys } from "./queries";

type CreateScanBody =
  paths["/api/v1/scans"]["post"]["requestBody"]["content"]["application/json"];

export function useCreateScan() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: CreateScanBody) => {
      const { data, error, response } = await client.POST("/api/v1/scans", {
        body,
      });
      if (error) {
        throw new ApiError(response.status, error, error);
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
        throw new ApiError(response.status, error, error);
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
