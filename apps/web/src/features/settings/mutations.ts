import { useMutation, useQueryClient } from "@tanstack/react-query";
import type { paths } from "@archlens/api-client";
import { client } from "@/lib/api-client";
import { ApiError } from "@/lib/api-error";
import { toast } from "sonner";
import { settingsKeys } from "./queries";

type SaveSettingsBody =
  paths["/api/v1/settings/bitbucket"]["put"]["requestBody"]["content"]["application/json"];
type TestConnectionBody =
  paths["/api/v1/settings/bitbucket/test"]["post"]["requestBody"]["content"]["application/json"];

export function useSaveSettings() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (data: SaveSettingsBody) => {
      const { data: result, error, response } = await client.PUT("/api/v1/settings/bitbucket", {
        body: data,
      });
      if (error) {
        throw new ApiError(response.status, error, error);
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
    mutationFn: async (data: TestConnectionBody) => {
      const { data: result, error, response } = await client.POST("/api/v1/settings/bitbucket/test", {
        body: data,
      });
      if (error) {
        throw new ApiError(response.status, error, error);
      }
      return result;
    },
  });
}
