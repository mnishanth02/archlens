/**
 * Structured API error for UI consumption.
 * Extracted from the legacy api.ts — used by both old and new client paths.
 */
export class ApiError extends Error {
  status: number;
  detail: string;
  code?: string;
  body: unknown;

  constructor(status: number, detail: unknown, body?: unknown) {
    const parsedDetail = parseApiErrorDetail(detail);
    const parsedBody = parsedDetail.message
      ? undefined
      : parseApiErrorDetail(body);
    const message = parsedDetail.message || parsedBody?.message || `HTTP ${status}`;

    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = message;
    this.code = parsedDetail.code ?? parsedBody?.code;
    this.body = body;
  }
}

function parseApiErrorDetail(
  detail: unknown,
): { message: string; code?: string } {
  if (typeof detail === "string") {
    return { message: detail };
  }

  if (detail && typeof detail === "object") {
    const data = detail as Record<string, unknown>;
    const nestedDetail =
      "detail" in data ? parseApiErrorDetail(data.detail) : undefined;
    const message =
      typeof data.message === "string"
        ? data.message
        : typeof data.error === "string"
          ? data.error
          : nestedDetail?.message || safeStringify(detail);
    const code =
      typeof data.code === "string" ? data.code : nestedDetail?.code;
    return { message, code };
  }

  return { message: "" };
}

function safeStringify(value: unknown): string {
  try {
    return JSON.stringify(value);
  } catch {
    return String(value);
  }
}
