import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ScanTable } from "@/components/scans/ScanTable";
import { CreateScanDialog } from "@/components/scans/CreateScanDialog";
import { ScanDetailSheet } from "@/components/scans/ScanDetailSheet";
import { RetryButton } from "@/components/scans/RetryButton";
import type { Paginated, ScanSummary, ScanDetail } from "@/types";

// ─── Mocks ──────────────────────────────────────────────────────────────────

vi.mock("@/features/scans/hooks", () => ({
  useScanList: vi.fn(),
  useScanDetail: vi.fn(),
  useScanRepoStatuses: vi.fn(),
  useCreateScan: vi.fn(),
  useRetryScan: vi.fn(),
}));

vi.mock("@/hooks/useSSE", () => ({
  useSSE: vi.fn(() => ({ connected: false, degraded: false, error: null })),
}));

// Silence sonner toasts in tests
vi.mock("sonner", () => ({
  toast: { success: vi.fn(), error: vi.fn() },
}));

import {
  useScanList,
  useScanDetail,
  useScanRepoStatuses,
  useCreateScan,
  useRetryScan,
} from "@/features/scans/hooks";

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

const mockScan: ScanSummary = {
  id: "scan-123",
  name: "My test scan",
  status: "succeeded",
  trigger_type: "manual",
  total_repos: 10,
  scanned: 8,
  failed: 2,
  created_at: new Date(Date.now() - 3600_000).toISOString(),
  updated_at: new Date(Date.now() - 1800_000).toISOString(),
};

const mockScanDetail: ScanDetail = {
  ...mockScan,
  parameters: {},
  error_log: [],
};

const mockPaginatedScans: Paginated<ScanSummary> = {
  items: [mockScan],
  page: 1,
  page_size: 20,
  total: 1,
};

const emptyPaginatedScans: Paginated<ScanSummary> = {
  items: [],
  page: 1,
  page_size: 20,
  total: 0,
};

const mockMutate = vi.fn();

// ─── Tests ───────────────────────────────────────────────────────────────────

describe("ScanTable", () => {
  beforeEach(() => {
    vi.mocked(useScanList).mockReturnValue({
      data: mockPaginatedScans,
      isLoading: false,
    } as unknown as ReturnType<typeof useScanList>);
  });

  it("renders scan table with paginated data", () => {
    renderWithProviders(<ScanTable onSelectScan={vi.fn()} />);

    expect(screen.getByText("My test scan")).toBeInTheDocument();
    expect(screen.getByText("Succeeded")).toBeInTheDocument();
    expect(screen.getByText("manual")).toBeInTheDocument();
  });

  it("shows 'No scans found' for empty state", () => {
    vi.mocked(useScanList).mockReturnValue({
      data: emptyPaginatedScans,
      isLoading: false,
    } as unknown as ReturnType<typeof useScanList>);

    renderWithProviders(<ScanTable onSelectScan={vi.fn()} />);

    expect(screen.getByText("No scans found.")).toBeInTheDocument();
  });

  it("calls onSelectScan when a row is clicked", () => {
    const onSelectScan = vi.fn();
    renderWithProviders(<ScanTable onSelectScan={onSelectScan} />);

    fireEvent.click(screen.getByText("My test scan"));
    expect(onSelectScan).toHaveBeenCalledWith("scan-123");
  });

  it("renders skeleton rows while loading", () => {
    vi.mocked(useScanList).mockReturnValue({
      data: undefined,
      isLoading: true,
    } as unknown as ReturnType<typeof useScanList>);

    renderWithProviders(<ScanTable onSelectScan={vi.fn()} />);

    // Skeletons render as divs with skeleton class; no table rows
    expect(screen.queryByText("My test scan")).not.toBeInTheDocument();
  });

  it("status filter select renders all options", async () => {
    renderWithProviders(<ScanTable onSelectScan={vi.fn()} />);

    // The Select trigger should show the "All statuses" option
    expect(screen.getByText("All statuses")).toBeInTheDocument();
  });

  it("generates fallback name for unnamed scan", () => {
    const unnamedScan: ScanSummary = { ...mockScan, id: "abcd1234efgh", name: null };
    vi.mocked(useScanList).mockReturnValue({
      data: { ...mockPaginatedScans, items: [unnamedScan] },
      isLoading: false,
    } as unknown as ReturnType<typeof useScanList>);

    renderWithProviders(<ScanTable onSelectScan={vi.fn()} />);
    expect(screen.getByText("Scan abcd1234")).toBeInTheDocument();
  });
});

describe("CreateScanDialog", () => {
  beforeEach(() => {
    vi.mocked(useCreateScan).mockReturnValue({
      mutate: mockMutate,
      isPending: false,
    } as unknown as ReturnType<typeof useCreateScan>);
  });

  it("renders project keys input when dialog is open", () => {
    renderWithProviders(
      <CreateScanDialog open={true} onOpenChange={vi.fn()} />,
    );

    expect(screen.getByText("New Scan")).toBeInTheDocument();
    expect(screen.getByPlaceholderText("e.g. PROJ, TEAM, INFRA")).toBeInTheDocument();
  });

  it("create button is disabled when project keys are empty", () => {
    renderWithProviders(
      <CreateScanDialog open={true} onOpenChange={vi.fn()} />,
    );

    const createBtn = screen.getByRole("button", { name: /create scan/i });
    expect(createBtn).toBeDisabled();
  });

  it("enables create button once project keys are entered", async () => {
    renderWithProviders(
      <CreateScanDialog open={true} onOpenChange={vi.fn()} />,
    );

    const input = screen.getByPlaceholderText("e.g. PROJ, TEAM, INFRA");
    fireEvent.change(input, { target: { value: "MYPROJ" } });

    const createBtn = screen.getByRole("button", { name: /create scan/i });
    expect(createBtn).not.toBeDisabled();
  });

  it("calls createScan.mutate on submit", async () => {
    renderWithProviders(
      <CreateScanDialog open={true} onOpenChange={vi.fn()} />,
    );

    fireEvent.change(
      screen.getByPlaceholderText("e.g. PROJ, TEAM, INFRA"),
      { target: { value: "MYPROJ" } },
    );
    fireEvent.click(screen.getByRole("button", { name: /create scan/i }));

    expect(mockMutate).toHaveBeenCalledWith(
      expect.objectContaining({ project_keys: ["MYPROJ"] }),
      expect.any(Object),
    );
  });

  it("does not render when closed", () => {
    renderWithProviders(
      <CreateScanDialog open={false} onOpenChange={vi.fn()} />,
    );

    expect(screen.queryByText("New Scan")).not.toBeInTheDocument();
  });
});

describe("ScanDetailSheet", () => {
  beforeEach(() => {
    vi.mocked(useScanDetail).mockReturnValue({
      data: mockScanDetail,
      isLoading: false,
    } as ReturnType<typeof useScanDetail>);

    vi.mocked(useScanRepoStatuses).mockReturnValue({
      data: { items: [], page: 1, page_size: 10, total: 0 },
      isLoading: false,
    } as unknown as ReturnType<typeof useScanRepoStatuses>);

    vi.mocked(useRetryScan).mockReturnValue({
      mutate: mockMutate,
      isPending: false,
    } as unknown as ReturnType<typeof useRetryScan>);
  });

  it("renders scan detail sheet when scanId is provided", async () => {
    renderWithProviders(
      <ScanDetailSheet scanId="scan-123" onClose={vi.fn()} />,
    );

    await waitFor(() => {
      expect(screen.getByText("Scan details")).toBeInTheDocument();
    });
  });

  it("shows retry button when scan has failures", async () => {
    renderWithProviders(
      <ScanDetailSheet scanId="scan-123" onClose={vi.fn()} />,
    );

    await waitFor(() => {
      expect(screen.getByText(/Retry 2 failed/i)).toBeInTheDocument();
    });
  });

  it("does not render when scanId is null", () => {
    renderWithProviders(<ScanDetailSheet scanId={null} onClose={vi.fn()} />);
    expect(screen.queryByText("Scan details")).not.toBeInTheDocument();
  });
});

describe("RetryButton", () => {
  beforeEach(() => {
    vi.mocked(useRetryScan).mockReturnValue({
      mutate: mockMutate,
      isPending: false,
    } as unknown as ReturnType<typeof useRetryScan>);
  });

  it("renders nothing when failedCount is 0", () => {
    renderWithProviders(
      <RetryButton scanId="scan-123" failedCount={0} />,
    );
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("shows retry button when failedCount > 0", () => {
    renderWithProviders(
      <RetryButton scanId="scan-123" failedCount={3} />,
    );
    expect(screen.getByRole("button", { name: /retry 3 failed/i })).toBeInTheDocument();
  });

  it("shows confirmation dialog on retry click", async () => {
    renderWithProviders(
      <RetryButton scanId="scan-123" failedCount={3} />,
    );

    fireEvent.click(screen.getByRole("button", { name: /retry 3 failed/i }));

    await waitFor(() => {
      expect(
        screen.getByText("Retry failed repositories?"),
      ).toBeInTheDocument();
    });
  });

  it("calls retryScan.mutate when confirmed", async () => {
    renderWithProviders(
      <RetryButton scanId="scan-123" failedCount={3} />,
    );

    fireEvent.click(screen.getByRole("button", { name: /retry 3 failed/i }));

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /^retry$/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /^retry$/i }));
    expect(mockMutate).toHaveBeenCalledWith("scan-123");
  });
});
