import { type ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { useAuth } from "./useAuth";

interface AuthGateProps {
  children: ReactNode;
}

/**
 * Wraps authenticated route subtrees.
 * If no token is present, redirects to /login preserving the intended destination.
 */
export function AuthGate({ children }: AuthGateProps) {
  const { isAuthenticated } = useAuth();
  const location = useLocation();

  if (!isAuthenticated) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  return <>{children}</>;
}
