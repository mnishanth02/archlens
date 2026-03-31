/**
 * Singleton typed API client instance.
 * All query/mutation files import from here instead of the old api.ts.
 */
import { createApiClient } from "@archlens/api-client";
import { getToken } from "@/features/auth/tokenStore";
import { apiBaseUrl } from "@/lib/env";

export const client = createApiClient({
  baseUrl: apiBaseUrl,
  getToken,
});
