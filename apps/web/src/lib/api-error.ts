/**
 * Structured API error for UI consumption.
 * Extracted from the legacy api.ts — used by both old and new client paths.
 */
export class ApiError extends Error {
  status: number;
  detail: string;
  body: unknown;

  constructor(status: number, detail: string, body?: unknown) {
    super(`API error ${status}: ${detail}`);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
    this.body = body;
  }
}
