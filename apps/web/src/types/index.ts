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

// ─── Pagination ──────────────────────────────────────────────────────────────

export interface Paginated<T> {
  items: T[];
  page: number;
  page_size: number;
  total: number;
}

// ─── API Error (matches backend ErrorResponse envelope) ──────────────────────

export interface ErrorDetail {
  code: string;
  message: string;
  details?: Record<string, unknown>;
  request_id?: string;
}

export interface ApiErrorEnvelope {
  error: ErrorDetail;
}

// ─── Auth ────────────────────────────────────────────────────────────────────

export interface AuthMeResponse {
  authenticated: boolean;
  subject: string;
}

// ─── Settings ────────────────────────────────────────────────────────────────

export interface BitbucketConfigRead {
  base_url: string;
  username: string;
  verify_ssl: boolean;
  pat_masked: string;
}

export interface BitbucketConfigCreate {
  base_url: string;
  username: string;
  verify_ssl?: boolean;
  pat: string;
}

export interface BitbucketConfigUpdate {
  base_url: string;
  username: string;
  verify_ssl?: boolean;
  pat?: string;
}

export interface BitbucketTestRequest {
  base_url: string;
  username: string;
  pat: string;
  verify_ssl?: boolean;
}

export interface BitbucketTestResponse {
  success: boolean;
  server_version?: string | null;
  error?: string | null;
}

// ─── Bitbucket Catalog ───────────────────────────────────────────────────────

export interface BitbucketProject {
  id: string;
  key: string;
  name: string;
  description?: string;
}

export interface BitbucketRepo {
  id: string;
  key: string;
  slug: string;
  name: string;
  description?: string;
  default_branch?: string;
}

// ─── Node & Edge Enums ──────────────────────────────────────────────────────

export type NodeType =
  | "Repository"
  | "Service"
  | "Database"
  | "Topic"
  | "ExternalSystem"
  | "CloudResource";

export type EdgeType =
  | "CONTAINS"
  | "CALLS"
  | "USES_DB"
  | "PUBLISHES_TO"
  | "CONSUMES_FROM"
  | "USES_CLOUD_RESOURCE";

export type EdgeStatus = "discovered" | "confirmed" | "rejected";

export type Confidence = "high" | "medium" | "low";

// ─── Scans ───────────────────────────────────────────────────────────────────

export type ScanStatus = "queued" | "running" | "succeeded" | "failed" | "partial";

export type TriggerType = "manual" | "scheduled" | "retry";

export interface ScanSummary {
  id: string;
  name: string | null;
  status: string;
  trigger_type: string;
  total_repos: number;
  scanned: number;
  failed: number;
  created_at: string;
  updated_at: string;
}

export interface ScanDetail extends ScanSummary {
  parameters: Record<string, unknown>;
  error_log: Array<Record<string, unknown>>;
}

export interface RepoRef {
  project_key: string;
  slug: string;
}

export interface ScanOptions {
  include_ai_summary?: boolean;
  max_parallel_repos?: number;
}

export interface ScanCreateRequest {
  name?: string;
  project_keys?: string[];
  repos?: RepoRef[];
  branch?: string;
  options?: ScanOptions;
}

export interface RetryRequest {
  mode: "failed_only";
}

export type RepoScanStatus = "queued" | "running" | "succeeded" | "failed";

export interface ScanRepoStatusItem {
  id: string;
  repo_id: string;
  project_key: string;
  repo_slug: string;
  repo_name: string;
  branch: string | null;
  status: string;
  warnings: string[];
  retries: number;
  started_at: string | null;
  completed_at: string | null;
  error_msg: string | null;
}

// ─── SSE Events ──────────────────────────────────────────────────────────────

export interface ScanEvent {
  event_type: string;
  scan_id: string;
  data: Record<string, unknown>;
}

// ─── Graph ───────────────────────────────────────────────────────────────────

export interface EvidenceItem {
  kind: "config" | "code" | "filename" | "manual";
  file?: string;
  locator?: string;
  detail: string;
  source_scan_id?: string;
  confidence: Confidence;
}

export interface NodeOut {
  id: string;
  type: string;
  name: string;
  repo_id?: string | null;
  metadata_json?: { [key: string]: unknown };
  created_at: string;
  updated_at: string;
}

export interface NodeAliasOut {
  id: number;
  alias: string;
  normalized_alias: string;
  source: string;
  created_at: string;
}

export interface NodeDetail extends NodeOut {
  aliases?: NodeAliasOut[];
}

export interface EdgeOut {
  id: string;
  source_id: string;
  target_id: string;
  type: string;
  confidence: string;
  evidence?: Array<{ [key: string]: unknown }> | null;
  evidence_count?: number;
  evidence_preview?: Array<{ [key: string]: unknown }>;
  status: string;
  first_seen_scan_id?: string | null;
  last_seen_scan_id?: string | null;
  curation_note?: string | null;
  curated_by?: string | null;
  curated_at?: string | null;
  metadata_json?: { [key: string]: unknown };
  created_at: string;
  updated_at: string;
}

export interface EdgeDetail extends EdgeOut {
  source_name?: string | null;
  target_name?: string | null;
}

export interface EdgeCurationRequest {
  status: "discovered" | "confirmed" | "rejected";
  note?: string;
}

export interface SubgraphResponse {
  nodes: NodeOut[];
  edges: EdgeOut[];
  truncated?: boolean;
  total_nodes_matched?: number;
}

export interface NeighborResponse {
  root: string;
  nodes: NodeOut[];
  edges: EdgeOut[];
}

// ─── Export ──────────────────────────────────────────────────────────────────

export type ExportFormat = "csv" | "json";
export type ExportScope = "nodes" | "edges" | "graph";
