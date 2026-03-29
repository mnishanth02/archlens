/// <reference types="vitest/globals" />
import "@testing-library/jest-dom";
import { configure } from "@testing-library/react";

configure({ asyncUtilTimeout: 2000 });

// Reset in-memory token store between tests to prevent state leakage
import { setToken } from "@/features/auth/tokenStore";
beforeEach(() => {
  setToken(null);
});
