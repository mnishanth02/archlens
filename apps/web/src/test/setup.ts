/// <reference types="vitest/globals" />
import "@testing-library/jest-dom";
import { configure } from "@testing-library/react";

configure({ asyncUtilTimeout: 2000 });

// ResizeObserver is not available in jsdom — polyfill for components that use it
// (e.g. Radix UI Dialog, Slider, ScrollArea)
if (typeof global.ResizeObserver === "undefined") {
  global.ResizeObserver = class ResizeObserver {
    observe() {}
    unobserve() {}
    disconnect() {}
  };
}

// Reset in-memory token store between tests to prevent state leakage
import { setToken } from "@/features/auth/tokenStore";
beforeEach(() => {
  setToken(null);
});
