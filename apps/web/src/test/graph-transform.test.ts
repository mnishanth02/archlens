import { describe, it, expect } from "vitest";
import {
  getNodeColor,
  getLinkColor,
  getLinkWidth,
  getLinkDash,
  transformSubgraph,
  mergeGraphData,
  NODE_COLORS,
  LINK_STATUS_COLORS,
} from "@/lib/graph-transform";
import type { SubgraphResponse } from "@/types";
import type { GraphData } from "@/types/graph";

const mockSubgraph: SubgraphResponse = {
  nodes: [
    {
      id: "n1",
      type: "Service",
      name: "auth-svc",
      repo_id: "r1",
      metadata_json: {},
      created_at: "2024-01-01T00:00:00Z",
      updated_at: "2024-01-01T00:00:00Z",
    },
    {
      id: "n2",
      type: "Database",
      name: "auth-db",
      repo_id: "r1",
      metadata_json: {},
      created_at: "2024-01-01T00:00:00Z",
      updated_at: "2024-01-01T00:00:00Z",
    },
  ],
  edges: [
    {
      id: "e1",
      source_id: "n1",
      target_id: "n2",
      type: "USES_DB",
      confidence: "high",
      evidence: [],
      status: "confirmed",
      first_seen_scan_id: null,
      last_seen_scan_id: null,
      curation_note: null,
      curated_by: null,
      curated_at: null,
      metadata_json: {},
      created_at: "2024-01-01T00:00:00Z",
      updated_at: "2024-01-01T00:00:00Z",
    },
  ],
};

describe("getNodeColor", () => {
  it("returns correct color for known node types", () => {
    expect(getNodeColor("Service")).toBe("#3b82f6");
    expect(getNodeColor("Database")).toBe("#f59e0b");
    expect(getNodeColor("Repository")).toBe("#6366f1");
  });

  it("returns fallback for unknown types", () => {
    expect(getNodeColor("Unknown")).toBe("#6b7280");
  });
});

describe("getLinkColor", () => {
  it("returns correct color for known statuses", () => {
    expect(getLinkColor("confirmed")).toBe("#22c55e");
    expect(getLinkColor("discovered")).toBe("#9ca3af");
    expect(getLinkColor("rejected")).toBe("#ef4444");
  });

  it("returns fallback for unknown status", () => {
    expect(getLinkColor("unknown")).toBe("#9ca3af");
  });
});

describe("getLinkWidth", () => {
  it("returns 0.5 for low confidence", () => {
    expect(getLinkWidth("low")).toBe(0.5);
  });

  it("returns 1.5 for non-low confidence", () => {
    expect(getLinkWidth("high")).toBe(1.5);
    expect(getLinkWidth("medium")).toBe(1.5);
  });
});

describe("getLinkDash", () => {
  it("returns dash pattern for low confidence", () => {
    expect(getLinkDash("low")).toEqual([4, 4]);
  });

  it("returns null for non-low confidence", () => {
    expect(getLinkDash("high")).toBeNull();
    expect(getLinkDash("medium")).toBeNull();
  });
});

describe("transformSubgraph", () => {
  it("converts API response nodes to GraphNode format", () => {
    const result = transformSubgraph(mockSubgraph);
    expect(result.nodes).toHaveLength(2);
    expect(result.nodes[0]).toEqual({
      id: "n1",
      name: "auth-svc",
      type: "Service",
      repo_id: "r1",
      metadata: {},
      color: NODE_COLORS.Service,
    });
  });

  it("renames edges→links and source_id/target_id→source/target", () => {
    const result = transformSubgraph(mockSubgraph);
    expect(result.links).toHaveLength(1);
    expect(result.links[0]).toEqual({
      source: "n1",
      target: "n2",
      id: "e1",
      type: "USES_DB",
      status: "confirmed",
      confidence: "high",
      color: LINK_STATUS_COLORS.confirmed,
    });
  });

  it("filters out links with missing node IDs", () => {
    const response: SubgraphResponse = {
      nodes: [mockSubgraph.nodes[0]], // only n1
      edges: mockSubgraph.edges, // edge references n2 which is missing
    };
    const result = transformSubgraph(response);
    expect(result.links).toHaveLength(0);
  });

  it("returns empty GraphData for empty input", () => {
    const result = transformSubgraph({ nodes: [], edges: [] });
    expect(result.nodes).toHaveLength(0);
    expect(result.links).toHaveLength(0);
  });
});

describe("mergeGraphData", () => {
  const base: GraphData = {
    nodes: [
      {
        id: "n1",
        name: "svc-a",
        type: "Service",
        repo_id: "r1",
        metadata: {},
        color: "#3b82f6",
      },
    ],
    links: [
      {
        id: "e1",
        source: "n1",
        target: "n2",
        type: "CALLS",
        status: "confirmed",
        confidence: "high",
        color: "#22c55e",
      },
    ],
  };

  const addition: GraphData = {
    nodes: [
      {
        id: "n1",
        name: "svc-a",
        type: "Service",
        repo_id: "r1",
        metadata: {},
        color: "#3b82f6",
      }, // duplicate
      {
        id: "n3",
        name: "svc-c",
        type: "Service",
        repo_id: "r2",
        metadata: {},
        color: "#3b82f6",
      },
    ],
    links: [
      {
        id: "e1",
        source: "n1",
        target: "n2",
        type: "CALLS",
        status: "confirmed",
        confidence: "high",
        color: "#22c55e",
      }, // duplicate
      {
        id: "e2",
        source: "n1",
        target: "n3",
        type: "CALLS",
        status: "discovered",
        confidence: "medium",
        color: "#9ca3af",
      },
    ],
  };

  it("deduplicates nodes by ID", () => {
    const merged = mergeGraphData(base, addition);
    expect(merged.nodes).toHaveLength(2); // n1 + n3
    expect(merged.nodes.map((n) => n.id).sort()).toEqual(["n1", "n3"]);
  });

  it("deduplicates links by ID", () => {
    const merged = mergeGraphData(base, addition);
    expect(merged.links).toHaveLength(2); // e1 + e2
    expect(merged.links.map((l) => l.id).sort()).toEqual(["e1", "e2"]);
  });

  it("returns a new object reference", () => {
    const merged = mergeGraphData(base, addition);
    expect(merged).not.toBe(base);
    expect(merged).not.toBe(addition);
    expect(merged.nodes).not.toBe(base.nodes);
    expect(merged.links).not.toBe(base.links);
  });
});
