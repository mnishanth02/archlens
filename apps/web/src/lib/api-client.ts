/**
 * Singleton typed API client instance.
 * All query/mutation files import from here instead of the old api.ts.
 */
import { createApiClient } from "@archlens/api-client";
import { getToken } from "@/features/auth/tokenStore";

const BASE_URL: string = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? window.location.origin;

export const client = createApiClient({
  baseUrl: BASE_URL,
  getToken,
});
