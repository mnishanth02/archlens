// ─── Auth ────────────────────────────────────────────────────────────────────

export interface TokenResponse {
  access_token: string;
  token_type: "bearer";
}

// ─── API Error Shape (mirrors FastAPI HTTPException) ─────────────────────────

export interface ApiErrorBody {
  detail: string | ValidationErrorDetail[];
}

export interface ValidationErrorDetail {
  loc: (string | number)[];
  msg: string;
  type: string;
}

// ─── Stub types for future phases (placeholders only) ────────────────────────
// These are intentionally minimal — they will be expanded in Phase 1+.
// They exist here so import paths are stable across phases.

export type NodeType =
  | "Repository"
  | "Service"
  | "Database"
  | "Topic"
  | "ExternalSystem"
  | "CloudResource";

export type EdgeType =
  | "CALLS"
  | "USES_DB"
  | "PUBLISHES_TO"
  | "CONSUMES_FROM"
  | "USES_CLOUD_RESOURCE"
  | "DEPENDS_ON";

export type ScanStatus = "queued" | "running" | "succeeded" | "failed" | "partial";
