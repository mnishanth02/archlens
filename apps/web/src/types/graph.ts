import type { NodeType, EdgeType, EdgeStatus, Confidence } from "@/types";

// ─── Force-Graph Visualization Types ─────────────────────────────────────────
// These are frontend-only types for react-force-graph-2d rendering.
// API-mirroring types live in @/types (index.ts).

export interface GraphNode {
  id: string;
  name: string;
  type: NodeType;
  repo_id?: string | null;
  metadata: Record<string, unknown>;
  x?: number;
  y?: number;
  color?: string;
}

export interface GraphLink {
  source: string;
  target: string;
  id: string;
  type: EdgeType;
  status: EdgeStatus;
  confidence: Confidence;
  color?: string;
}

export interface GraphData {
  nodes: GraphNode[];
  links: GraphLink[];
}

export type GraphSelection =
  | { kind: "node"; nodeId: string }
  | { kind: "edge"; edgeId: string }
  | null;

export interface GraphFilterState {
  rootNodeId: string | null;
  depth: 1 | 2 | 3;
  nodeTypes: Set<NodeType>;
  edgeTypes: Set<EdgeType>;
  edgeStatuses: Set<EdgeStatus>;
  confidences: Set<Confidence>;
  repoId: string | null;
  scanId: string | null;
  searchQuery: string;
}
