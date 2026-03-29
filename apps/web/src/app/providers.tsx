import { type ReactNode } from "react";
import { RouterProvider } from "react-router-dom";
import { QueryClientProvider } from "@tanstack/react-query";
import { ReactQueryDevtools } from "@tanstack/react-query-devtools";
import { Toaster } from "@/components/ui/sonner";
import { queryClient } from "@/lib/query-client";
import { router } from "./router";

interface ProvidersProps {
  children?: ReactNode;
}

/**
 * Top-level provider tree.
 * Order matters:
 *   1. QueryClientProvider — must be above anything that uses useQuery
 *   2. RouterProvider — renders the router (which renders all route components)
 *   3. Toaster — renders outside the route tree to be always available
 */
export function Providers({ children: _children }: ProvidersProps) {
  return (
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
      <Toaster position="bottom-right" richColors />
      <ReactQueryDevtools initialIsOpen={false} />
    </QueryClientProvider>
  );
}
