import { useCallback, useState } from "react";
import { api } from "@/lib/api";
import type { TokenResponse } from "@/types";

const TOKEN_KEY = "archlens_token";

export interface AuthState {
  token: string | null;
  isAuthenticated: boolean;
  login: (token: string) => void;
  logout: () => void;
  exchangeToken: (rawToken: string) => Promise<void>;
}

export function useAuth(): AuthState {
  const [token, setToken] = useState<string | null>(
    () => localStorage.getItem(TOKEN_KEY),
  );

  const login = useCallback((newToken: string) => {
    localStorage.setItem(TOKEN_KEY, newToken);
    setToken(newToken);
  }, []);

  const logout = useCallback(() => {
    localStorage.removeItem(TOKEN_KEY);
    setToken(null);
  }, []);

  /**
   * Exchanges a raw PAT (or test token) for a signed JWT from the API.
   * On failure, clears any existing token.
   */
  const exchangeToken = useCallback(
    async (rawToken: string) => {
      const response = await api.post<TokenResponse>("/api/v1/auth/token", {
        token: rawToken,
      });
      login(response.access_token);
    },
    [login],
  );

  return {
    token,
    isAuthenticated: token !== null,
    login,
    logout,
    exchangeToken,
  };
}
