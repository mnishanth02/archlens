/// <reference types="vitest/globals" />
import "@testing-library/jest-dom";
import { configure } from "@testing-library/react";

configure({ asyncUtilTimeout: 2000 });

// Reset localStorage between tests to prevent state leakage
beforeEach(() => {
  localStorage.clear();
});
