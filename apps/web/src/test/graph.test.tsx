import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter, RouterProvider } from "react-router-dom";
import { QueryClientProvider, QueryClient } from "@tanstack/react-query";
import { TooltipProvider } from "@/components/ui/tooltip";
import { AuthProvider } from "@/features/auth/AuthContext";
import { GraphPage } from "@/pages/graph/GraphPage";

// Mock react-force-graph-2d since it uses canvas
vi.mock("react-force-graph-2d", () => ({
  default: vi.fn().mockImplementation(({ graphData, onNodeClick }) => {
    return (
      <div data-testid="mock-force-graph">
        {graphData?.nodes?.map((node: { id: string; name: string }) => (
          <button
            key={node.id}
            data-testid={`node-${node.id}`}
            onClick={() => onNodeClick?.(node)}
          >
            {node.name}
          </button>
        ))}
      </div>
    );
  }),
}));

// Mock sonner
vi.mock("sonner", () => ({
  toast: {
    error: vi.fn(),
    warning: vi.fn(),
    success: vi.fn(),
  },
}));

function renderWithProviders(
  ui: React.ReactElement,
  initialEntries = ["/graph"],
) {
  const testQueryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const router = createMemoryRouter(
    [{ path: "/graph", element: ui }],
    { initialEntries },
  );
  return render(
    <QueryClientProvider client={testQueryClient}>
      <AuthProvider>
        <TooltipProvider>
          <RouterProvider router={router} />
        </TooltipProvider>
      </AuthProvider>
    </QueryClientProvider>,
  );
}

describe("GraphPage", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders empty state with search prompt", () => {
    renderWithProviders(<GraphPage />);
    expect(
      screen.getByText("Search for a node to begin exploring the graph."),
    ).toBeInTheDocument();
  });

  it("renders search input", () => {
    renderWithProviders(<GraphPage />);
    expect(
      screen.getByPlaceholderText("Search nodes…"),
    ).toBeInTheDocument();
  });

  it("renders filter sidebar with sections", () => {
    renderWithProviders(<GraphPage />);
    expect(screen.getByText("Filters")).toBeInTheDocument();
    expect(screen.getByText("Node Types")).toBeInTheDocument();
    expect(screen.getByText("Edge Types")).toBeInTheDocument();
    expect(screen.getByText("Edge Status")).toBeInTheDocument();
    expect(screen.getByText("Confidence")).toBeInTheDocument();
    expect(screen.getByText("Depth")).toBeInTheDocument();
  });

  it("renders legend", () => {
    renderWithProviders(<GraphPage />);
    // Legend includes "confirmed" status and "low" confidence line style
    // Use getAllByText since node types also appear in filters sidebar
    expect(screen.getAllByText("Repository").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("Service").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("confirmed").length).toBeGreaterThanOrEqual(1);
  });

  it("can toggle filter sidebar", async () => {
    const user = userEvent.setup();
    renderWithProviders(<GraphPage />);

    // Filters visible initially
    expect(screen.getByText("Filters")).toBeInTheDocument();

    // Click toggle
    const toggleBtn = screen.getByLabelText("Hide filters");
    await user.click(toggleBtn);

    // Filters hidden
    expect(screen.queryByText("Reset")).not.toBeInTheDocument();
  });
});
