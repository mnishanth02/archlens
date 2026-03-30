import { useMutation, useQueryClient } from "@tanstack/react-query";
import { client } from "@/lib/api-client";
import { ApiError } from "@/lib/api-error";
import { toast } from "sonner";
import { settingsKeys } from "./queries";
import type {
  BitbucketConfigUpdate,
  BitbucketTestRequest,
} from "@/types";

export function useSaveSettings() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (data: BitbucketConfigUpdate) => {
      const { data: result, error, response } = await client.PUT("/api/v1/settings/bitbucket", {
        // cast needed: verify_ssl is optional in @/types but required in generated schema
        body: data as never,
      });
      if (error) {
        throw new ApiError(response.status, (error as { detail?: string })?.detail ?? response.statusText, error);
      }
      return result;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: settingsKeys.bitbucket() });
      toast.success("Settings saved successfully");
    },
    onError: (error) => {
      const message =
        error instanceof ApiError ? error.detail : "Failed to save settings";
      toast.error(message);
    },
  });
}

export function useTestConnection() {
  return useMutation({
    mutationFn: async (data: BitbucketTestRequest) => {
      const { data: result, error, response } = await client.POST("/api/v1/settings/bitbucket/test", {
        // cast needed: verify_ssl is optional in @/types but required in generated schema
        body: data as never,
      });
      if (error) {
        throw new ApiError(response.status, (error as { detail?: string })?.detail ?? response.statusText, error);
      }
      return result;
    },
  });
}
