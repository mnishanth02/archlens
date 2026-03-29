import { createContext, useCallback, useContext, useState, type ReactNode } from "react";
import { api } from "@/lib/api";
import type { TokenResponse } from "@/types";
import { setToken as setStoredToken } from "./tokenStore";

export interface AuthState {
  token: string | null;
  isAuthenticated: boolean;
  login: (token: string) => void;
  logout: () => void;
  exchangeToken: (rawToken: string) => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

interface AuthProviderProps {
  children: ReactNode;
}

/**
 * Provides auth state to the entire app.
 * Token is kept in React state + a module-level variable (for api.ts).
 * No localStorage — page refresh requires re-login.
 */
export function AuthProvider({ children }: AuthProviderProps) {
  const [token, setToken] = useState<string | null>(null);

  const login = useCallback((newToken: string) => {
    setStoredToken(newToken);
    setToken(newToken);
  }, []);

  const logout = useCallback(() => {
    setStoredToken(null);
    setToken(null);
  }, []);

  const exchangeToken = useCallback(
    async (rawToken: string) => {
      const response = await api.post<TokenResponse>("/api/v1/auth/token", {
        token: rawToken,
      });
      login(response.access_token);
    },
    [login],
  );

  return (
    <AuthContext.Provider
      value={{ token, isAuthenticated: token !== null, login, logout, exchangeToken }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthState {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
}
