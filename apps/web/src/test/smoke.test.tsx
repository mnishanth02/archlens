import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router-dom";
import { QueryClientProvider, QueryClient } from "@tanstack/react-query";
import { AuthProvider } from "@/features/auth/AuthContext";
import { LoginPage } from "@/features/auth/LoginPage";

function renderWithProviders(ui: React.ReactElement, initialEntries = ["/"]) {
  const testQueryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const router = createMemoryRouter(
    [{ path: "/", element: ui }],
    { initialEntries },
  );
  return render(
    <QueryClientProvider client={testQueryClient}>
      <AuthProvider>
        <RouterProvider router={router} />
      </AuthProvider>
    </QueryClientProvider>,
  );
}

describe("LoginPage smoke test", () => {
  it("renders the connect form", () => {
    renderWithProviders(<LoginPage />);
    expect(screen.getByText("ArchLens")).toBeInTheDocument();
    expect(
      screen.getByPlaceholderText("Bitbucket PAT"),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /connect/i }),
    ).toBeInTheDocument();
  });

  it("disables the button when input is empty", () => {
    renderWithProviders(<LoginPage />);
    expect(screen.getByRole("button", { name: /connect/i })).toBeDisabled();
  });
});
