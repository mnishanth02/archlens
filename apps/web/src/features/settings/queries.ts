import { queryOptions } from "@tanstack/react-query";
import { client } from "@/lib/api-client";
import { ApiError } from "@/lib/api-error";

export const settingsKeys = {
  all: ["settings"] as const,
  bitbucket: () => [...settingsKeys.all, "bitbucket"] as const,
};

export const bitbucketConfigQuery = () =>
  queryOptions({
    queryKey: settingsKeys.bitbucket(),
    queryFn: async () => {
      const result = await client.GET("/api/v1/settings/bitbucket");
      if (!result.response.ok) {
        const err = result.error as { detail?: string } | undefined;
        const detail = err?.detail ?? result.response.statusText;
        throw new ApiError(result.response.status, detail, result.error);
      }
      return result.data!;
    },
    retry: (failureCount, error) => {
      if (error instanceof ApiError && error.status === 404) return false;
      return failureCount < 1;
    },
  });
