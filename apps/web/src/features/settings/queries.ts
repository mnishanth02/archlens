import { queryOptions } from "@tanstack/react-query";
import { ApiError, api } from "@/lib/api";
import type { BitbucketConfigRead } from "@/types";

export const settingsKeys = {
  all: ["settings"] as const,
  bitbucket: () => [...settingsKeys.all, "bitbucket"] as const,
};

export const bitbucketConfigQuery = () =>
  queryOptions({
    queryKey: settingsKeys.bitbucket(),
    queryFn: () => api.get<BitbucketConfigRead>("/api/v1/settings/bitbucket"),
    retry: (failureCount, error) => {
      if (error instanceof ApiError && error.status === 404) return false;
      return failureCount < 1;
    },
  });
