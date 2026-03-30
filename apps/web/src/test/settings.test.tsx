import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { AuthProvider } from "@/features/auth/AuthContext";
import { SettingsPage } from "@/pages/settings/SettingsPage";
import type { BitbucketConfigRead } from "@/types";

function createTestQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: false, gcTime: 0 },
      mutations: { retry: false },
    },
  });
}

function renderWithProviders(ui: React.ReactElement) {
  const queryClient = createTestQueryClient();
  return render(
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <MemoryRouter initialEntries={["/settings"]}>{ui}</MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>,
  );
}

const mockConfig: BitbucketConfigRead = {
  base_url: "https://bitbucket.example.com",
  username: "admin",
  verify_ssl: true,
  pat_masked: "****abcd",
};

beforeEach(() => {
  vi.restoreAllMocks();
});

describe("SettingsPage", () => {
  it("renders loading skeleton initially", () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(
      () => new Promise(() => {}), // never resolves
    );
    renderWithProviders(<SettingsPage />);
    expect(screen.getByText("Settings")).toBeInTheDocument();
  });

  it("renders form with existing config", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify(mockConfig), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );

    renderWithProviders(<SettingsPage />);

    await waitFor(() => {
      expect(
        screen.getByText("Bitbucket Server Configuration"),
      ).toBeInTheDocument();
    });

    const baseUrlInput = screen.getByPlaceholderText(
      "https://bitbucket.example.com",
    );
    expect(baseUrlInput).toBeInTheDocument();
  });

  it("shows first-setup alert when API returns 404", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ detail: "Not found" }), {
        status: 404,
        headers: { "Content-Type": "application/json" },
      }),
    );

    renderWithProviders(<SettingsPage />);

    await waitFor(() => {
      expect(
        screen.getByText(/No Bitbucket configuration found/),
      ).toBeInTheDocument();
    });
  });

  it("shows error alert for non-404 errors", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ detail: "Server error" }), {
        status: 500,
        headers: { "Content-Type": "application/json" },
      }),
    );

    renderWithProviders(<SettingsPage />);

    await waitFor(() => {
      expect(screen.getByText(/Failed to load settings/)).toBeInTheDocument();
    });
  });
});
