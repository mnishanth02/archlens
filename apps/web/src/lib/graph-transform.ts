import type {
  SubgraphResponse,
  NodeOut,
  EdgeOut,
  NodeType,
  EdgeType,
  EdgeStatus,
  Confidence,
} from "@/types";
import type { GraphNode, GraphLink, GraphData } from "@/types/graph";

// ─── Color Maps ──────────────────────────────────────────────────────────────

export const NODE_COLORS: Record<NodeType, string> = {
  Repository: "#6366f1", // indigo
  Service: "#3b82f6", // blue
  Database: "#f59e0b", // amber
  Topic: "#8b5cf6", // violet
  ExternalSystem: "#ef4444", // red
  CloudResource: "#10b981", // emerald
};

export const LINK_STATUS_COLORS: Record<EdgeStatus, string> = {
  discovered: "#9ca3af", // gray
  confirmed: "#22c55e", // green
  rejected: "#ef4444", // red
};

// ─── Shape Maps ──────────────────────────────────────────────────────────────

export type NodeShape =
  | "circle"
  | "square"
  | "diamond"
  | "triangle"
  | "pentagon"
  | "hexagon";

export const NODE_SHAPES: Record<NodeType, NodeShape> = {
  Repository: "circle",
  Service: "square",
  Database: "diamond",
  Topic: "triangle",
  ExternalSystem: "pentagon",
  CloudResource: "hexagon",
};

// ─── Transform Functions ─────────────────────────────────────────────────────

export function getNodeColor(type: string): string {
  return NODE_COLORS[type as NodeType] ?? "#6b7280";
}

export function getLinkColor(status: string): string {
  return LINK_STATUS_COLORS[status as EdgeStatus] ?? "#9ca3af";
}

export function getLinkWidth(confidence: string): number {
  return confidence === "low" ? 0.5 : 1.5;
}

export function getLinkDash(confidence: string): number[] | null {
  return confidence === "low" ? [4, 4] : null;
}

export function transformSubgraph(response: SubgraphResponse): GraphData {
  const nodes: GraphNode[] = response.nodes.map((n: NodeOut) => ({
    id: n.id,
    name: n.name,
    type: n.type as NodeType,
    repo_id: n.repo_id,
    metadata: n.metadata_json ?? {},
    color: getNodeColor(n.type),
  }));

  const nodeIds = new Set(nodes.map((n) => n.id));

  // CRITICAL: rename edges→links, source_id/target_id→source/target
  const links: GraphLink[] = response.edges
    .filter(
      (e: EdgeOut) => nodeIds.has(e.source_id) && nodeIds.has(e.target_id),
    )
    .map((e: EdgeOut) => ({
      source: e.source_id,
      target: e.target_id,
      id: e.id,
      type: e.type as EdgeType,
      status: e.status as EdgeStatus,
      confidence: e.confidence as Confidence,
      color: getLinkColor(e.status),
    }));

  return { nodes, links };
}

export function mergeGraphData(
  existing: GraphData,
  addition: GraphData,
): GraphData {
  const nodeMap = new Map(existing.nodes.map((n) => [n.id, n]));
  for (const n of addition.nodes) {
    if (!nodeMap.has(n.id)) nodeMap.set(n.id, n);
  }

  const linkMap = new Map(existing.links.map((l) => [l.id, l]));
  for (const l of addition.links) {
    if (!linkMap.has(l.id)) linkMap.set(l.id, l);
  }

  // Return NEW object to trigger ForceGraph2D re-render
  return {
    nodes: [...nodeMap.values()],
    links: [...linkMap.values()],
  };
}

// ─── Canvas Drawing ──────────────────────────────────────────────────────────

export function drawNodeShape(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  size: number,
  shape: NodeShape,
  color: string,
): void {
  ctx.fillStyle = color;
  ctx.beginPath();

  switch (shape) {
    case "circle":
      ctx.arc(x, y, size, 0, 2 * Math.PI);
      break;
    case "square":
      ctx.rect(x - size, y - size, size * 2, size * 2);
      break;
    case "diamond":
      ctx.moveTo(x, y - size * 1.2);
      ctx.lineTo(x + size, y);
      ctx.lineTo(x, y + size * 1.2);
      ctx.lineTo(x - size, y);
      break;
    case "triangle":
      ctx.moveTo(x, y - size * 1.2);
      ctx.lineTo(x + size, y + size * 0.7);
      ctx.lineTo(x - size, y + size * 0.7);
      break;
    case "pentagon": {
      const a = (2 * Math.PI) / 5;
      for (let i = 0; i < 5; i++) {
        const angle = a * i - Math.PI / 2;
        const px = x + size * Math.cos(angle);
        const py = y + size * Math.sin(angle);
        if (i === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      }
      break;
    }
    case "hexagon": {
      const a = (2 * Math.PI) / 6;
      for (let i = 0; i < 6; i++) {
        const angle = a * i;
        const px = x + size * Math.cos(angle);
        const py = y + size * Math.sin(angle);
        if (i === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      }
      break;
    }
  }

  ctx.closePath();
  ctx.fill();
}
