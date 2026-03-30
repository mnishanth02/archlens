/**
 * Typed API client factory using openapi-fetch.
 *
 * Usage:
 *   import { createApiClient } from "@archlens/api-client";
 *   const api = createApiClient({ baseUrl: "/api/v1", getToken: () => tokenStore.getToken() });
 */
import createClient, { type Middleware } from "openapi-fetch";
import type { paths } from "./schema.js";

export interface ClientOptions {
  baseUrl: string;
  getToken?: () => string | null;
}

function authMiddleware(getToken: () => string | null): Middleware {
  return {
    async onRequest({ request }) {
      const token = getToken();
      if (token) {
        request.headers.set("Authorization", `Bearer ${token}`);
      }
      return request;
    },
  };
}

export function createApiClient(options: ClientOptions) {
  // Use a lazy fetch wrapper so test spies on globalThis.fetch are effective
  const client = createClient<paths>({
    baseUrl: options.baseUrl,
    fetch: (input: Request) => globalThis.fetch(input),
  });
  if (options.getToken) {
    client.use(authMiddleware(options.getToken));
  }
  return client;
}

export type ApiClient = ReturnType<typeof createApiClient>;
