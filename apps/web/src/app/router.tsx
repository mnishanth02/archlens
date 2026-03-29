import { createBrowserRouter, Navigate } from "react-router-dom";
import { AppLayout } from "@/components/layout/AppLayout";
import { AuthGate } from "@/features/auth/AuthGate";
import { LoginPage } from "@/features/auth/LoginPage";
import { ScansPage } from "@/pages/scans/ScansPage";
import { GraphPage } from "@/pages/graph/GraphPage";
import { SettingsPage } from "@/pages/settings/SettingsPage";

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
        element: <ScansPage />,
      },
      {
        path: "graph",
        element: <GraphPage />,
      },
      {
        path: "settings",
        element: <SettingsPage />,
      },
    ],
  },
]);
