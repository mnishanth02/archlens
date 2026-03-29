/**
 * In-memory token store shared between React context and api.ts.
 * Avoids localStorage to prevent XSS token theft.
 * Page refresh requires re-authentication (secure by design).
 */
let currentToken: string | null = null;

export function getToken(): string | null {
  return currentToken;
}

export function setToken(token: string | null): void {
  currentToken = token;
}
