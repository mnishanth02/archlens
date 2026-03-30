import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryRouter, RouterProvider } from "react-router-dom";
import type {
  NodeDetail,
  EdgeDetail,
  NeighborResponse,
  EvidenceItem,
} from "@/types";

// ─── Mocks ──────────────────────────────────────────────────────────────────

vi.mock("@/features/nodes/hooks", () => ({
  useNodeDetail: vi.fn(),
  useNodeNeighbors: vi.fn(),
}));

vi.mock("@/features/edges/hooks", () => ({
  useEdgeDetail: vi.fn(),
  // Default: return a no-op stub so components that use useCurateEdge don't crash
  // when the describe block doesn't set up the mock explicitly.
  useCurateEdge: vi.fn(() => ({ mutate: vi.fn(), isPending: false })),
}));

vi.mock("sonner", () => ({
  toast: { success: vi.fn(), error: vi.fn() },
}));

import { useNodeDetail, useNodeNeighbors } from "@/features/nodes/hooks";
import { useEdgeDetail, useCurateEdge } from "@/features/edges/hooks";
import { toast } from "sonner";

import { NodeDetailPanel } from "@/components/panels/NodeDetailPanel";
import { EdgeDetailPanel } from "@/components/panels/EdgeDetailPanel";
import { CurationControls } from "@/components/panels/CurationControls";
import { ExportModal } from "@/components/common/ExportModal";
import { NeighborList } from "@/components/panels/NeighborList";

// ─── Helpers ────────────────────────────────────────────────────────────────

function makeQueryClient() {
  return new QueryClient({ defaultOptions: { queries: { retry: false } } });
}

function renderWithProviders(ui: React.ReactElement) {
  const router = createMemoryRouter([{ path: "/", element: ui }], {
    initialEntries: ["/"],
  });
  return render(
    <QueryClientProvider client={makeQueryClient()}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
}

// ─── Fixtures ────────────────────────────────────────────────────────────────

const mockNode: NodeDetail = {
  id: "node-1",
  type: "Service",
  name: "my-service",
  repo_id: "PROJ/my-repo",
  metadata_json: { language: "Python", port: "8080" },
  aliases: [
    {
      id: 1,
      alias: "my-svc",
      normalized_alias: "my-svc",
      source: "code",
      created_at: "2024-01-01T00:00:00Z",
    },
  ],
  created_at: "2024-01-01T00:00:00Z",
  updated_at: "2024-01-02T00:00:00Z",
};

const mockEvidence: EvidenceItem[] = [
  {
    kind: "code",
    file: "src/client.ts",
    locator: "line:42",
    detail: "HTTP call detected",
    source_scan_id: "scan-abc",
    confidence: "high",
  },
];

const mockEdge: EdgeDetail = {
  id: "edge-1",
  source_id: "node-1",
  target_id: "node-2",
  source_name: "my-service",
  target_name: "other-service",
  type: "CALLS",
  confidence: "high",
  evidence: mockEvidence as unknown as Array<{ [key: string]: unknown }>,
  status: "discovered",
  first_seen_scan_id: "scan-abc",
  last_seen_scan_id: "scan-abc",
  curation_note: null,
  curated_by: null,
  curated_at: null,
  created_at: "2024-01-01T00:00:00Z",
  updated_at: "2024-01-02T00:00:00Z",
};

const mockNeighborResponse: NeighborResponse = {
  root: "node-1",
  nodes: [
    {
      id: "node-2",
      type: "Database",
      name: "my-db",
      repo_id: null,
      metadata_json: {},
      created_at: "2024-01-01T00:00:00Z",
      updated_at: "2024-01-01T00:00:00Z",
    },
    {
      id: "node-3",
      type: "Service",
      name: "upstream-service",
      repo_id: null,
      metadata_json: {},
      created_at: "2024-01-01T00:00:00Z",
      updated_at: "2024-01-01T00:00:00Z",
    },
  ],
  edges: [
    {
      id: "e-out",
      source_id: "node-1",
      target_id: "node-2",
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
    {
      id: "e-in",
      source_id: "node-3",
      target_id: "node-1",
      type: "CALLS",
      confidence: "medium",
      evidence: [],
      status: "discovered",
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

const mockMutate = vi.fn();

// ─── Tests ───────────────────────────────────────────────────────────────────

describe("NodeDetailPanel", () => {
  beforeEach(() => {
    vi.mocked(useNodeDetail).mockReturnValue({
      data: mockNode,
      isLoading: false,
      isError: false,
      error: null,
    } as unknown as ReturnType<typeof useNodeDetail>);

    vi.mocked(useNodeNeighbors).mockReturnValue({
      data: mockNeighborResponse,
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useNodeNeighbors>);
  });

  it("renders node metadata and aliases", async () => {
    renderWithProviders(
      <NodeDetailPanel
        nodeId="node-1"
        onClose={vi.fn()}
        onNavigate={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(screen.getByText("my-service")).toBeInTheDocument();
    });

    expect(screen.getByText("Service")).toBeInTheDocument();
    expect(screen.getByText("PROJ/my-repo")).toBeInTheDocument();
    expect(screen.getByText("language")).toBeInTheDocument();
    expect(screen.getByText("Python")).toBeInTheDocument();
    expect(screen.getByText("my-svc")).toBeInTheDocument();
    expect(screen.getByText("code")).toBeInTheDocument();
  });

  it("does not render when nodeId is null", () => {
    renderWithProviders(
      <NodeDetailPanel
        nodeId={null}
        onClose={vi.fn()}
        onNavigate={vi.fn()}
      />,
    );
    expect(screen.queryByText("Node Details")).not.toBeInTheDocument();
  });

  it("closes and toasts on 404 error", async () => {
    const onClose = vi.fn();
    vi.mocked(useNodeDetail).mockReturnValue({
      data: undefined,
      isLoading: false,
      isError: true,
      error: new Error("not found"),
    } as unknown as ReturnType<typeof useNodeDetail>);

    renderWithProviders(
      <NodeDetailPanel
        nodeId="node-missing"
        onClose={onClose}
        onNavigate={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(onClose).toHaveBeenCalled();
    });
    expect(toast.error).toHaveBeenCalledWith("Node not found");
  });
});

describe("EdgeDetailPanel", () => {
  beforeEach(() => {
    vi.mocked(useEdgeDetail).mockReturnValue({
      data: mockEdge,
      isLoading: false,
      isError: false,
      error: null,
    } as unknown as ReturnType<typeof useEdgeDetail>);
  });

  it("renders edge with evidence", async () => {
    renderWithProviders(
      <EdgeDetailPanel edgeId="edge-1" onClose={vi.fn()} />,
    );

    await waitFor(() => {
      expect(screen.getByText("my-service")).toBeInTheDocument();
    });

    expect(screen.getByText("other-service")).toBeInTheDocument();
    expect(screen.getByText("CALLS")).toBeInTheDocument();
    // "Discovered" appears in StatusBadge AND CurationControls radio — use getAllByText
    expect(screen.getAllByText("Discovered").length).toBeGreaterThanOrEqual(1);
    // "High" appears in both edge confidence badge and evidence item badge
    expect(screen.getAllByText("High").length).toBeGreaterThanOrEqual(1);
    // Evidence accordion trigger
    expect(screen.getByText("Evidence (1)")).toBeInTheDocument();
    // Evidence item kind badge
    expect(screen.getByText("Code")).toBeInTheDocument();
  });

  it("does not render when edgeId is null", () => {
    renderWithProviders(<EdgeDetailPanel edgeId={null} onClose={vi.fn()} />);
    expect(screen.queryByText("Edge Details")).not.toBeInTheDocument();
  });

  it("closes and toasts on 404 error", async () => {
    const { ApiError } = await import("@/lib/api");
    const onClose = vi.fn();

    vi.mocked(useEdgeDetail).mockReturnValue({
      data: undefined,
      isLoading: false,
      isError: true,
      error: new ApiError(404, "Not found", {}),
    } as unknown as ReturnType<typeof useEdgeDetail>);

    renderWithProviders(
      <EdgeDetailPanel edgeId="edge-missing" onClose={onClose} />,
    );

    await waitFor(() => {
      expect(onClose).toHaveBeenCalled();
    });
    expect(toast.error).toHaveBeenCalledWith("Edge not found");
  });
});

describe("CurationControls — save with optimistic update", () => {
  beforeEach(() => {
    vi.mocked(useCurateEdge).mockReturnValue({
      mutate: mockMutate,
      isPending: false,
    } as unknown as ReturnType<typeof useCurateEdge>);
    mockMutate.mockReset();
  });

  it("save button disabled when no changes", () => {
    renderWithProviders(
      <CurationControls
        edgeId="edge-1"
        currentStatus="discovered"
        currentNote={null}
      />,
    );
    expect(screen.getByRole("button", { name: /save/i })).toBeDisabled();
  });

  it("save button enabled after status change", async () => {
    renderWithProviders(
      <CurationControls
        edgeId="edge-1"
        currentStatus="discovered"
        currentNote={null}
      />,
    );

    fireEvent.click(screen.getByLabelText("Confirm"));

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /save/i })).not.toBeDisabled();
    });
  });

  it("calls mutate on save (confirmed status)", async () => {
    renderWithProviders(
      <CurationControls
        edgeId="edge-1"
        currentStatus="discovered"
        currentNote={null}
      />,
    );

    fireEvent.click(screen.getByLabelText("Confirm"));
    fireEvent.click(screen.getByRole("button", { name: /save/i }));

    expect(mockMutate).toHaveBeenCalledWith({
      edgeId: "edge-1",
      body: { status: "confirmed", note: undefined },
    });
  });

  it("shows reject confirmation dialog before mutating", async () => {
    renderWithProviders(
      <CurationControls
        edgeId="edge-1"
        currentStatus="discovered"
        currentNote={null}
      />,
    );

    fireEvent.click(screen.getByLabelText("Reject"));
    fireEvent.click(screen.getByRole("button", { name: /save/i }));

    await waitFor(() => {
      expect(screen.getByText("Reject this edge?")).toBeInTheDocument();
    });

    // Confirm the rejection
    fireEvent.click(screen.getByRole("button", { name: /^reject$/i }));
    expect(mockMutate).toHaveBeenCalledWith({
      edgeId: "edge-1",
      body: { status: "rejected", note: undefined },
    });
  });
});

describe("ExportModal — opens and triggers download", () => {
  const mockFetch = vi.fn();

  beforeEach(() => {
    global.fetch = mockFetch;
    mockFetch.mockResolvedValue({
      ok: true,
      blob: () => Promise.resolve(new Blob(["data"], { type: "text/csv" })),
    });

    // Mock URL.createObjectURL / revokeObjectURL only — do NOT mock
    // document.body.appendChild because React needs it to mount components.
    global.URL.createObjectURL = vi.fn(() => "blob:mock-url");
    global.URL.revokeObjectURL = vi.fn();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders modal with scope and format options", () => {
    renderWithProviders(
      <ExportModal
        open={true}
        onOpenChange={vi.fn()}
        currentFilters={{}}
      />,
    );

    expect(screen.getByText("Export Graph Data")).toBeInTheDocument();
    expect(screen.getByLabelText("Nodes only")).toBeInTheDocument();
    expect(screen.getByLabelText("Edges only")).toBeInTheDocument();
    expect(screen.getByLabelText("Full subgraph")).toBeInTheDocument();
    expect(screen.getByLabelText("CSV")).toBeInTheDocument();
    expect(screen.getByLabelText("JSON")).toBeInTheDocument();
  });

  it("calls fetch with correct URL on export click", async () => {
    renderWithProviders(
      <ExportModal
        open={true}
        onOpenChange={vi.fn()}
        currentFilters={{ root_node_id: "node-1" }}
      />,
    );

    expect(
      screen.getByText("Export will apply your current graph filters."),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /^export$/i }));

    await waitFor(() => {
      expect(mockFetch).toHaveBeenCalledWith(
        expect.stringContaining("/api/v1/export/graph"),
        expect.any(Object),
      );
    });

    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining("root_node_id=node-1"),
      expect.any(Object),
    );
  });

  it("shows toast and closes modal on success", async () => {
    const onOpenChange = vi.fn();
    renderWithProviders(
      <ExportModal
        open={true}
        onOpenChange={onOpenChange}
        currentFilters={{}}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: /^export$/i }));

    await waitFor(() => {
      expect(toast.success).toHaveBeenCalledWith("Export downloaded");
    });
    expect(onOpenChange).toHaveBeenCalledWith(false);
  });

  it("shows error toast and keeps modal open on failure", async () => {
    const onOpenChange = vi.fn();
    mockFetch.mockResolvedValue({ ok: false, status: 500, statusText: "Internal Server Error" });

    renderWithProviders(
      <ExportModal
        open={true}
        onOpenChange={onOpenChange}
        currentFilters={{}}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: /^export$/i }));

    await waitFor(() => {
      expect(toast.error).toHaveBeenCalledWith(
        expect.stringContaining("Export failed"),
      );
    });
    // Modal stays open — onOpenChange should NOT be called with false
    expect(onOpenChange).not.toHaveBeenCalledWith(false);
  });
});

describe("NeighborList — groups by direction", () => {
  it("groups neighbors into Outgoing and Incoming sections", () => {
    renderWithProviders(
      <NeighborList
        rootNodeId="node-1"
        nodes={mockNeighborResponse.nodes}
        edges={mockNeighborResponse.edges}
        onNavigate={vi.fn()}
      />,
    );

    expect(screen.getByText(/outgoing/i)).toBeInTheDocument();
    expect(screen.getByText(/incoming/i)).toBeInTheDocument();
    // Outgoing: node-1 → node-2 (my-db)
    expect(screen.getByText("my-db")).toBeInTheDocument();
    // Incoming: node-3 → node-1 (upstream-service)
    expect(screen.getByText("upstream-service")).toBeInTheDocument();
  });

  it("calls onNavigate when a neighbor is clicked", async () => {
    const onNavigate = vi.fn();
    renderWithProviders(
      <NeighborList
        rootNodeId="node-1"
        nodes={mockNeighborResponse.nodes}
        edges={mockNeighborResponse.edges}
        onNavigate={onNavigate}
      />,
    );

    fireEvent.click(screen.getByText("my-db"));
    expect(onNavigate).toHaveBeenCalledWith("node-2");
  });

  it("shows empty state when no neighbors", () => {
    renderWithProviders(
      <NeighborList
        rootNodeId="node-1"
        nodes={[]}
        edges={[]}
        onNavigate={vi.fn()}
      />,
    );
    expect(screen.getByText("No neighbors found.")).toBeInTheDocument();
  });
});
