import { lazy, Suspense } from "react";
import { createBrowserRouter, Navigate } from "react-router-dom";
import { AppLayout } from "@/components/layout/AppLayout";
import { AuthGate } from "@/features/auth/AuthGate";
import { LoginPage } from "@/features/auth/LoginPage";

// Code-split page-level routes (Phase 4 Stream C / E6)
const ScansPage = lazy(() =>
  import("@/pages/scans/ScansPage").then((m) => ({ default: m.ScansPage })),
);
const GraphPage = lazy(() =>
  import("@/pages/graph/GraphPage").then((m) => ({ default: m.GraphPage })),
);
const SettingsPage = lazy(() =>
  import("@/pages/settings/SettingsPage").then((m) => ({
    default: m.SettingsPage,
  })),
);

function SuspenseRoute({ children }: { children: React.ReactNode }) {
  return (
    <Suspense
      fallback={
        <div className="flex h-full items-center justify-center">
          Loading…
        </div>
      }
    >
      {children}
    </Suspense>
  );
}

export const router = createBrowserRouter([
  {
    path: "/login",
    element: <LoginPage />,
  },
  {
    path: "/",
    element: (
      <AuthGate>
        <AppLayout />
      </AuthGate>
    ),
    children: [
      {
        index: true,
        element: <Navigate to="/scans" replace />,
      },
      {
        path: "scans",
        element: (
          <SuspenseRoute>
            <ScansPage />
          </SuspenseRoute>
        ),
      },
      {
        path: "graph",
        element: (
          <SuspenseRoute>
            <GraphPage />
          </SuspenseRoute>
        ),
      },
      {
        path: "settings",
        element: (
          <SuspenseRoute>
            <SettingsPage />
          </SuspenseRoute>
        ),
      },
    ],
  },
]);
