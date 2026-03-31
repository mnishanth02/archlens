import { ErrorBoundary } from "@/components/errors/ErrorBoundary";
import { Providers } from "./providers";

/**
 * Root component. Thin wrapper — all provider composition is in providers.tsx.
 * This separation makes it easy to swap providers in tests.
 */
export function App() {
  return (
    <ErrorBoundary>
      <Providers />
    </ErrorBoundary>
  );
}
