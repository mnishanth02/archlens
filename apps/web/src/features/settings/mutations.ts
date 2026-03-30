import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ApiError, api } from "@/lib/api";
import { toast } from "sonner";
import { settingsKeys } from "./queries";
import type {
  BitbucketConfigRead,
  BitbucketConfigUpdate,
  BitbucketTestRequest,
  BitbucketTestResponse,
} from "@/types";

export function useSaveSettings() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (data: BitbucketConfigUpdate) => {
      try {
        return await api.put<BitbucketConfigRead>("/api/v1/settings/bitbucket", data);
      } catch (err) {
        if (err instanceof ApiError && err.status === 404) {
          return api.post<BitbucketConfigRead>("/api/v1/settings/bitbucket", {
            ...data,
            pat: data.pat ?? "",
          });
        }
        throw err;
      }
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: settingsKeys.bitbucket() });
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
    mutationFn: (data: BitbucketTestRequest) =>
      api.post<BitbucketTestResponse>("/api/v1/settings/bitbucket/test", data),
  });
}
