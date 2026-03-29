# Phase 0 — Frontend Scaffold Implementation Plan (`apps/web`)

> **Scope**: Pure scaffolding. No business logic, no real API calls, no graph rendering. Every page is a placeholder. The goal is a fully wired, buildable, testable React 19 + Vite-compatible + shadcn/ui + TanStack Query + React Router v7 application that an AI agent can extend one feature at a time.

> **Toolchain update (2026-03-29)**: The preferred command surface is now **Vite+** (`vite-plus` / `vp`), backed by **Vite 8** and **Vitest 4.1+**. This document still describes the standard Vite-compatible file layout (`vite.config.ts`, `@vitejs/plugin-react`, `@tailwindcss/vite`) because Vite+ intentionally reuses it. The dedicated migration work is tracked in [`upgrade-frontend-toolchain-vite-plus-1.md`](./upgrade-frontend-toolchain-vite-plus-1.md).

---

## Table of Contents

1. [Bootstrap Sequence](#1-bootstrap-sequence)
2. [package.json — Exact Dependencies](#2-packagejson--exact-dependencies)
3. [TypeScript Configuration](#3-typescript-configuration)
4. [Vite Configuration](#4-vite-configuration)
5. [Tailwind CSS v4 Setup](#5-tailwind-css-v4-setup)
6. [ESLint Configuration](#6-eslint-configuration)
7. [Vitest Configuration](#7-vitest-configuration)
8. [shadcn/ui Initialization](#8-shadcnui-initialization)
9. [Entry Point — `main.tsx` and `index.html`](#9-entry-point--maintsx-and-indexhtml)
10. [TanStack Query Client — `lib/query-client.ts`](#10-tanstack-query-client--libquery-clientts)
11. [API Client — `lib/api.ts`](#11-api-client--libapiuts)
12. [Shared Types — `types/index.ts`](#12-shared-types--typesindexts)
13. [Auth Feature — `features/auth/`](#13-auth-feature--featuresauth)
14. [Router — `app/router.tsx`](#14-router--approutertsx)
15. [Providers — `app/providers.tsx`](#15-providers--appproviderstsx)
16. [Root Component — `app/App.tsx`](#16-root-component--appapptsx)
17. [Layout Components — `components/layout/`](#17-layout-components--componentslayout)
18. [Placeholder Pages](#18-placeholder-pages)
19. [Empty Folder Scaffolds (`.gitkeep`)](#19-empty-folder-scaffolds-gitkeep)
20. [Test Setup File](#20-test-setup-file)
21. [Smoke Test](#21-smoke-test)
22. [Complete File Tree](#22-complete-file-tree)
23. [Gotchas and Pitfall Register](#23-gotchas-and-pitfall-register)

---

## 1. Bootstrap Sequence

Run these steps in order. **Do not mix them** — each step depends on the previous one being correct.

```bash
# 1. Create the app directory (from monorepo root)
mkdir -p apps/web

# 2. Scaffold with Vite — use the react-ts template
cd apps/web
pnpm create vite@latest . --template react-ts
# When prompted "Current directory is not empty" → select "Ignore files and continue"

# 3. Install base dependencies (exact versions from Section 2)
pnpm install

# 4. Initialize shadcn/ui AFTER Vite scaffold is in place
#    Use the Vite target flag (-t vite) — this avoids Next.js-specific prompts
pnpm dlx shadcn@latest init -t vite
# Interactive prompts:
#   Style:           New York
#   Base color:      Zinc
#   CSS variables:   Yes

# 5. Add shadcn components needed for Phase 0 layout
pnpm dlx shadcn@latest add button card input sidebar breadcrumb separator skeleton sonner

# 6. Return to monorepo root and verify workspace linkage
cd ../..
pnpm install
```

> **Why `shadcn@latest init -t vite`?**
> The `-t vite` flag was introduced in shadcn CLI v2.x to configure `components.json` correctly for Vite projects (no RSC, CSS-first Tailwind v4, correct alias resolution). Without it, `init` may attempt to add Next.js-specific imports (`next/font`, `next/navigation`) to the generated config.

---

## 2. `package.json` — Exact Dependencies

**File: `apps/web/package.json`**

```json
{
  "name": "@archlens/web",
  "private": true,
  "version": "0.1.0",
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "tsc -b && vite build",
    "preview": "vite preview",
    "test": "vitest run",
    "test:watch": "vitest",
    "test:ui": "vitest --ui",
    "lint": "eslint ."
  },
  "dependencies": {
    "@tanstack/react-query": "^5.95.2",
    "@tanstack/react-query-devtools": "^5.95.2",
    "class-variance-authority": "^0.7.1",
    "clsx": "^2.1.1",
    "lucide-react": "^1.7.0",
    "react": "^19.2.4",
    "react-dom": "^19.2.4",
    "react-force-graph-2d": "^1.29.1",
    "react-router": "^7.13.2",
    "react-router-dom": "^7.13.2",
    "tailwind-merge": "^3.5.0"
  },
  "devDependencies": {
    "@eslint/js": "^10.0.1",
    "@tailwindcss/vite": "^4.2.2",
    "@testing-library/jest-dom": "^6.9.1",
    "@testing-library/react": "^16.3.2",
    "@testing-library/user-event": "^14.6.1",
    "@types/react": "^19.2.14",
    "@types/react-dom": "^19.2.3",
    "@vitejs/plugin-react": "^6.0.1",
    "eslint": "^10.1.0",
    "eslint-plugin-react-hooks": "^7.0.1",
    "eslint-plugin-react-refresh": "^0.5.2",
    "globals": "^17.4.0",
    "jsdom": "^29.0.1",
    "tailwindcss": "^4.2.2",
    "typescript": "~6.0.2",
    "typescript-eslint": "^8.57.2",
    "vite": "^8.0.3",
    "vitest": "^4.1.2"
  }
}
```

**Live version check source:** npm registry on 2026-03-29. `vite-plus` itself is currently `0.1.14`; that upgrade is captured separately because it changes command flow, CI setup, and config consolidation rather than just package pins.

**Dependency notes:**

| Package | Reason for inclusion |
|---|---|
| `react-force-graph-2d` | Installed now so Phase 2 graph work has no dependency upgrade mid-stream |
| `react-router` + `react-router-dom` | v7 ships both; `react-router` is the core, `react-router-dom` adds DOM bindings. Import from `react-router-dom` in all components. |
| `@tanstack/react-query-devtools` | Dev tool only, but listed in `dependencies` (not `devDependencies`) because it must be tree-shaken at build time via the `process.env.NODE_ENV` check — Vite handles this correctly |
| `@radix-ui/*` | Not listed explicitly; shadcn CLI installs the required subset per-component |
| No `postcss` / `autoprefixer` | Tailwind v4 with `@tailwindcss/vite` does **not** require a `postcss.config.js`. The Vite plugin handles PostCSS internally. Adding one manually causes double-processing. |

---

## 3. TypeScript Configuration

### `apps/web/tsconfig.json`

This is the project-level composite config. It just references the two sub-configs.

```json
{
  "files": [],
  "references": [
    { "path": "./tsconfig.app.json" },
    { "path": "./tsconfig.node.json" }
  ]
}
```

### `apps/web/tsconfig.app.json`

The runtime config that applies to `src/`.

```json
{
  "compilerOptions": {
    "target": "ES2022",
    "useDefineForClassFields": true,
    "lib": ["ES2022", "DOM", "DOM.Iterable"],
    "module": "ESNext",
    "skipLibCheck": true,

    /* Bundler mode */
    "moduleResolution": "bundler",
    "allowImportingTsExtensions": true,
    "isolatedModules": true,
    "moduleDetection": "force",
    "noEmit": true,
    "jsx": "react-jsx",

    /* Strict mode */
    "strict": true,
    "noUnusedLocals": true,
    "noUnusedParameters": true,
    "noFallthroughCasesInSwitch": true,

    /* Path aliases */
    "baseUrl": ".",
    "paths": {
      "@/*": ["./src/*"]
    },

    /* Vite client types for import.meta.env */
    "types": ["vite/client"]
  },
  "include": ["src"]
}
```

### `apps/web/tsconfig.node.json`

Config for Vite config files and other Node.js tooling files.

```json
{
  "compilerOptions": {
    "target": "ES2022",
    "lib": ["ES2022"],
    "module": "ESNext",
    "moduleResolution": "bundler",
    "allowImportingTsExtensions": true,
    "isolatedModules": true,
    "moduleDetection": "force",
    "noEmit": true,
    "strict": true
  },
  "include": ["vite.config.ts", "vitest.config.ts"]
}
```

**Gotcha — `noUnusedLocals` / `noUnusedParameters`:**
These are enabled in strict mode. Empty placeholder components and scaffold files will trigger errors if they import types they don't use. Use `_` prefix convention (`_params`) for intentional unused params, or disable per-file with `// eslint-disable-next-line` only when needed. Never disable at the tsconfig level.

---

## 4. Vite Configuration

**File: `apps/web/vite.config.ts`**

```typescript
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { resolve } from "path";

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(), // Must come after react() plugin
  ],
  resolve: {
    alias: {
      "@": resolve(__dirname, "./src"),
    },
  },
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: "http://localhost:8000",
        changeOrigin: true,
        // Do NOT rewrite — the FastAPI backend expects /api/v1/... as-is
      },
    },
  },
  build: {
    outDir: "dist",
    sourcemap: true,
  },
  test: {
    // Vitest config is in vitest.config.ts — do NOT duplicate here
  },
});
```

**Why `@tailwindcss/vite` instead of PostCSS?**
Tailwind v4 ships a first-party Vite plugin (`@tailwindcss/vite`) that hooks directly into Vite's transform pipeline. It is faster than PostCSS (no separate process), requires zero `postcss.config.js`, and is the [officially recommended integration](https://tailwindcss.com/docs/installation/vite) for Vite projects. Using the PostCSS path with Tailwind v4 is supported but deprecated and slower.

**Why no `/api` path rewrite?**
The FastAPI backend exposes routes at `/api/v1/...`. A rewrite rule that strips `/api` would break all URL construction. The proxy only forwards — it does not transform the path.

---

## 5. Tailwind CSS v4 Setup

Tailwind v4 shifts from `tailwind.config.ts` JavaScript config to **CSS-first configuration** using `@theme` directive inside your main CSS file. There is no `tailwind.config.ts` file for v4.

### `apps/web/src/index.css`

```css
/* 1. Import Tailwind v4 — replaces @tailwind base/components/utilities */
@import "tailwindcss";

/* 2. shadcn/ui requires CSS variables for theming.
      These are generated by `shadcn init` and must be preserved exactly. */
@layer base {
  :root {
    --background: 0 0% 100%;
    --foreground: 240 10% 3.9%;
    --card: 0 0% 100%;
    --card-foreground: 240 10% 3.9%;
    --popover: 0 0% 100%;
    --popover-foreground: 240 10% 3.9%;
    --primary: 240 5.9% 10%;
    --primary-foreground: 0 0% 98%;
    --secondary: 240 4.8% 95.9%;
    --secondary-foreground: 240 5.9% 10%;
    --muted: 240 4.8% 95.9%;
    --muted-foreground: 240 3.8% 46.1%;
    --accent: 240 4.8% 95.9%;
    --accent-foreground: 240 5.9% 10%;
    --destructive: 0 84.2% 60.2%;
    --destructive-foreground: 0 0% 98%;
    --border: 240 5.9% 90%;
    --input: 240 5.9% 90%;
    --ring: 240 10% 3.9%;
    --radius: 0.5rem;
    --chart-1: 12 76% 61%;
    --chart-2: 173 58% 39%;
    --chart-3: 197 37% 24%;
    --chart-4: 43 74% 66%;
    --chart-5: 27 87% 67%;

    /* Sidebar-specific tokens required by shadcn Sidebar component */
    --sidebar-background: 0 0% 98%;
    --sidebar-foreground: 240 5.3% 26.1%;
    --sidebar-primary: 240 5.9% 10%;
    --sidebar-primary-foreground: 0 0% 98%;
    --sidebar-accent: 240 4.8% 95.9%;
    --sidebar-accent-foreground: 240 5.9% 10%;
    --sidebar-border: 220 13% 91%;
    --sidebar-ring: 217.2 91.2% 59.8%;
  }

  .dark {
    --background: 240 10% 3.9%;
    --foreground: 0 0% 98%;
    --card: 240 10% 3.9%;
    --card-foreground: 0 0% 98%;
    --popover: 240 10% 3.9%;
    --popover-foreground: 0 0% 98%;
    --primary: 0 0% 98%;
    --primary-foreground: 240 5.9% 10%;
    --secondary: 240 3.7% 15.9%;
    --secondary-foreground: 0 0% 98%;
    --muted: 240 3.7% 15.9%;
    --muted-foreground: 240 5% 64.9%;
    --accent: 240 3.7% 15.9%;
    --accent-foreground: 0 0% 98%;
    --destructive: 0 62.8% 30.6%;
    --destructive-foreground: 0 0% 98%;
    --border: 240 3.7% 15.9%;
    --input: 240 3.7% 15.9%;
    --ring: 240 4.9% 83.9%;
    --chart-1: 220 70% 50%;
    --chart-2: 160 60% 45%;
    --chart-3: 30 80% 55%;
    --chart-4: 280 65% 60%;
    --chart-5: 340 75% 55%;

    --sidebar-background: 240 5.9% 10%;
    --sidebar-foreground: 240 4.8% 95.9%;
    --sidebar-primary: 224.3 76.3% 48%;
    --sidebar-primary-foreground: 0 0% 100%;
    --sidebar-accent: 240 3.7% 15.9%;
    --sidebar-accent-foreground: 240 4.8% 95.9%;
    --sidebar-border: 240 3.7% 15.9%;
    --sidebar-ring: 217.2 91.2% 59.8%;
  }
}

/* 3. shadcn/ui base styles */
@layer base {
  * {
    @apply border-border;
  }
  body {
    @apply bg-background text-foreground;
  }
}

/* 4. Tailwind v4 theme extension via @theme
      Use this to add custom design tokens on top of the base scale.
      Do NOT redefine Tailwind's built-in tokens here — only additions. */
@theme {
  /* Custom font stack */
  --font-sans: "Inter", ui-sans-serif, system-ui, sans-serif;

  /* App-specific animation durations */
  --animate-duration-fast: 150ms;
  --animate-duration-normal: 250ms;
}
```

**Gotcha — `@import "tailwindcss"` vs `@tailwind` directives:**
Tailwind v4 uses `@import "tailwindcss"` as the single entry point. The old `@tailwind base; @tailwind components; @tailwind utilities;` directives from v3 do **not** exist in v4 and will throw a parse error. If you find them in generated files, replace them with the single `@import` statement.

**Gotcha — CSS variable format for shadcn/ui:**
shadcn/ui expects CSS variables in `<hue> <saturation> <lightness>` format (e.g., `240 10% 3.9%`) without the `hsl()` wrapper. The `cn()` utility and Tailwind config in `components.json` generate `hsl(var(--variable))` at usage sites. If you put `hsl(...)` in the variable value itself, colors double-wrap and render incorrectly.

---

## 6. ESLint Configuration

**File: `apps/web/eslint.config.mjs`**

```javascript
import js from "@eslint/js";
import globals from "globals";
import reactHooks from "eslint-plugin-react-hooks";
import reactRefresh from "eslint-plugin-react-refresh";
import tseslint from "typescript-eslint";

export default tseslint.config(
  // Ignore built artifacts
  { ignores: ["dist", "coverage"] },

  // Base JS recommended rules
  js.configs.recommended,

  // TypeScript strict recommended rules
  ...tseslint.configs.recommendedTypeChecked,

  // TypeScript language options (required for type-checked rules)
  {
    languageOptions: {
      parserOptions: {
        project: ["./tsconfig.app.json", "./tsconfig.node.json"],
        tsconfigRootDir: import.meta.dirname,
      },
    },
  },

  // React-specific rules
  {
    files: ["**/*.{ts,tsx}"],
    plugins: {
      "react-hooks": reactHooks,
      "react-refresh": reactRefresh,
    },
    languageOptions: {
      globals: {
        ...globals.browser,
      },
    },
    rules: {
      ...reactHooks.configs.recommended.rules,
      "react-refresh/only-export-components": [
        "warn",
        { allowConstantExport: true },
      ],
      // These are covered by TypeScript strict mode; redundant in TS projects
      "@typescript-eslint/no-explicit-any": "error",
      "@typescript-eslint/no-unused-vars": [
        "error",
        { argsIgnorePattern: "^_", varsIgnorePattern: "^_" },
      ],
    },
  },

  // Relax type-checked rules for config files that don't have full TS types
  {
    files: ["*.config.ts", "*.config.mjs", "*.config.js"],
    extends: [tseslint.configs.disableTypeChecked],
  },
);
```

**Gotcha — `recommendedTypeChecked` requires `parserOptions.project`:**
`tseslint.configs.recommendedTypeChecked` enables rules that need the TypeScript compiler service (e.g., `@typescript-eslint/await-thenable`, `@typescript-eslint/no-misused-promises`). These rules will error at lint time — not just report — if `parserOptions.project` is not set. The config above sets it explicitly.

---

## 7. Vitest Configuration

**File: `apps/web/vitest.config.ts`**

```typescript
import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
import { resolve } from "path";

export default defineConfig({
  plugins: [react()],
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    css: true,          // Process CSS imports (needed for shadcn components)
    coverage: {
      provider: "v8",
      reporter: ["text", "json", "html"],
      exclude: [
        "node_modules/",
        "src/test/",
        "**/*.d.ts",
        "**/*.config.*",
        "src/main.tsx",
      ],
    },
  },
  resolve: {
    alias: {
      "@": resolve(__dirname, "./src"),
    },
  },
});
```

**Why a separate `vitest.config.ts` and not inline in `vite.config.ts`?**
Vitest can read test config from `vite.config.ts` via the `test` key, but this requires `@vitejs/plugin-react` in the Vite config to also handle test transforms. Keeping them separate avoids the `@tailwindcss/vite` plugin running during test execution (it has no meaningful effect in jsdom and adds startup overhead). The separate config is leaner and matches the official Vitest docs pattern for Vite+React projects.

**File: `apps/web/src/test/setup.ts`**

```typescript
import "@testing-library/jest-dom";

// Suppress React 19 act() warnings in test output
// React 19 makes these warnings more prominent but they're expected in RTL usage
import { configure } from "@testing-library/react";

configure({ asyncUtilTimeout: 2000 });
```

---

## 8. shadcn/ui Initialization

After running `pnpm dlx shadcn@latest init -t vite`, the CLI generates `components.json`. Verify it matches this exactly:

**File: `apps/web/components.json`**

```json
{
  "$schema": "https://ui.shadcn.com/schema.json",
  "style": "new-york",
  "rsc": false,
  "tsx": true,
  "tailwind": {
    "config": "",
    "css": "src/index.css",
    "baseColor": "zinc",
    "cssVariables": true,
    "prefix": ""
  },
  "aliases": {
    "components": "@/components",
    "utils": "@/lib/utils",
    "ui": "@/components/ui",
    "lib": "@/lib",
    "hooks": "@/hooks"
  },
  "iconLibrary": "lucide"
}
```

**Key fields:**

| Field | Value | Reason |
|---|---|---|
| `style` | `"new-york"` | Slightly more opinionated than `default`; better defaults for dashboard/enterprise UIs |
| `rsc` | `false` | This is a pure Vite SPA — no server components |
| `tailwind.config` | `""` | Empty string = Tailwind v4 CSS-first mode. Non-empty value tells shadcn CLI to look for a `tailwind.config.ts`, which does not exist in v4. |
| `tailwind.css` | `"src/index.css"` | Points to your CSS entry. shadcn CLI appends CSS variable blocks here during `add`. |
| `aliases.ui` | `"@/components/ui"` | All shadcn-generated components land in `src/components/ui/`. Do not move them. |

**Generated utility file: `apps/web/src/lib/utils.ts`**

shadcn `init` generates this file. Preserve it exactly:

```typescript
import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}
```

`cn()` is used in every shadcn component. The combination of `clsx` (handles arrays/conditionals/objects) and `twMerge` (deduplicates conflicting Tailwind classes like `p-4 p-6` → `p-6`) is required for shadcn components to work correctly. Do not replace with a simpler alternative.

---

## 9. Entry Point — `main.tsx` and `index.html`

**File: `apps/web/index.html`**

```html
<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <link rel="icon" type="image/svg+xml" href="/favicon.svg" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>ArchLens</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/main.tsx"></script>
  </body>
</html>
```

**File: `apps/web/src/main.tsx`**

```tsx
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./index.css";
import { App } from "./app/App";

const rootElement = document.getElementById("root");
if (!rootElement) {
  throw new Error("Root element #root not found in index.html");
}

createRoot(rootElement).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
```

**Why the null guard on `rootElement`?**
TypeScript strict mode types `getElementById` as `HTMLElement | null`. `createRoot` requires `HTMLElement`. The guard throws early with a clear message rather than a confusing null reference crash. `StrictMode` wraps the entire tree — React 19 StrictMode runs effects twice in development to surface side-effect bugs.

**File: `apps/web/public/favicon.svg`**

```svg
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" fill="none">
  <rect width="32" height="32" rx="6" fill="#18181b"/>
  <circle cx="16" cy="16" r="6" stroke="#a1a1aa" stroke-width="2"/>
  <circle cx="8" cy="8" r="2.5" fill="#52525b"/>
  <circle cx="24" cy="8" r="2.5" fill="#52525b"/>
  <circle cx="8" cy="24" r="2.5" fill="#52525b"/>
  <circle cx="24" cy="24" r="2.5" fill="#52525b"/>
  <line x1="10" y1="10" x2="14" y2="14" stroke="#52525b" stroke-width="1.5"/>
  <line x1="22" y1="10" x2="18" y2="14" stroke="#52525b" stroke-width="1.5"/>
  <line x1="10" y1="22" x2="14" y2="18" stroke="#52525b" stroke-width="1.5"/>
  <line x1="22" y1="22" x2="18" y2="18" stroke="#52525b" stroke-width="1.5"/>
</svg>
```

---

## 10. TanStack Query Client — `lib/query-client.ts`

**File: `apps/web/src/lib/query-client.ts`**

```typescript
import { QueryClient } from "@tanstack/react-query";

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,          // Data is fresh for 30s; no background refetch within this window
      gcTime: 5 * 60 * 1000,     // Unused cache entries are garbage-collected after 5 minutes
      retry: 1,                   // Retry failed queries once before surfacing an error
      refetchOnWindowFocus: false, // Disable focus-triggered refetch — confusing in graph UIs
      refetchOnReconnect: true,    // Reconnect refetch is safe and expected
    },
    mutations: {
      retry: 0, // Never auto-retry mutations — let the user decide to resubmit
    },
  },
});
```

**Why these specific defaults?**

| Setting | Value | Reason |
|---|---|---|
| `staleTime: 30_000` | 30 seconds | Scan/graph data doesn't change frequently. Prevents hammering the API on every component mount. |
| `gcTime: 5m` | 5 minutes | Keeps cached graph data alive during navigation without holding memory indefinitely. |
| `retry: 1` | Once | Network blips happen; a single retry handles transient failures without hiding real errors. |
| `refetchOnWindowFocus: false` | off | Graph data fetching on tab switch creates confusing UI flicker and unnecessary load. |
| Mutation `retry: 0` | Never | Auto-retrying mutations (e.g., scan triggers, edge curation) can create duplicates or inconsistent state. |

**Note on singleton export:**
Export a single shared `queryClient` instance. Importing this in `providers.tsx` ensures the entire app shares one cache. Do not create a `new QueryClient()` in render — this resets the cache on every render.

---

## 11. API Client — `lib/api.ts`

**File: `apps/web/src/lib/api.ts`**

```typescript
/**
 * Handwritten API client for ArchLens frontend.
 * This is the source of truth for all API access until Phase 3,
 * when it will be replaced by generated code from `packages/api-client`.
 *
 * Design: thin fetch wrapper that:
 * - Attaches Bearer token from localStorage on every request
 * - Throws ApiError for non-2xx responses with structured data
 * - Supports path params + query string params
 */

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly detail: string,
    public readonly body: unknown,
  ) {
    super(`API error ${status}: ${detail}`);
    this.name = "ApiError";
  }
}

function getToken(): string | null {
  return localStorage.getItem("archlens_token");
}

function buildUrl(path: string, params?: Record<string, string>): string {
  const base =
    import.meta.env.VITE_API_BASE_URL ?? window.location.origin;
  const url = new URL(path, base);
  if (params) {
    Object.entries(params).forEach(([k, v]) => url.searchParams.set(k, v));
  }
  return url.toString();
}

async function request<T>(
  method: string,
  path: string,
  options: {
    params?: Record<string, string>;
    body?: unknown;
  } = {},
): Promise<T> {
  const token = getToken();
  const headers: HeadersInit = {
    "Content-Type": "application/json",
    Accept: "application/json",
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const response = await fetch(buildUrl(path, options.params), {
    method,
    headers,
    body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
  });

  if (!response.ok) {
    let detail = response.statusText;
    let body: unknown = null;
    try {
      body = await response.json();
      // FastAPI returns { detail: string | object } for errors
      if (
        body !== null &&
        typeof body === "object" &&
        "detail" in body &&
        typeof (body as Record<string, unknown>).detail === "string"
      ) {
        detail = (body as { detail: string }).detail;
      }
    } catch {
      // Non-JSON error body — use statusText
    }
    throw new ApiError(response.status, detail, body);
  }

  // 204 No Content — return undefined cast to T
  if (response.status === 204) {
    return undefined as T;
  }

  return response.json() as Promise<T>;
}

export const api = {
  get<T>(path: string, params?: Record<string, string>): Promise<T> {
    return request<T>("GET", path, { params });
  },

  post<T>(path: string, body?: unknown): Promise<T> {
    return request<T>("POST", path, { body });
  },

  put<T>(path: string, body?: unknown): Promise<T> {
    return request<T>("PUT", path, { body });
  },

  patch<T>(path: string, body?: unknown): Promise<T> {
    return request<T>("PATCH", path, { body });
  },

  delete<T = void>(path: string): Promise<T> {
    return request<T>("DELETE", path);
  },
};
```

**Design decisions:**

1. **Not a class** — exported as a plain object (`api.get`, `api.post`) for cleaner import syntax and easier mocking in tests (`vi.spyOn(api, 'get')`).
2. **`ApiError` class** — extends `Error` so `instanceof ApiError` works in `catch` blocks. Carries `status`, `detail`, and raw `body` for granular error handling in components.
3. **`VITE_API_BASE_URL` env var** — when running in Docker behind nginx, the frontend origin IS the API origin and no explicit base URL is needed. In development, the Vite proxy handles `/api` forwarding. The env var override handles edge cases (e.g., staging environments with split domains).
4. **204 handling** — FastAPI returns 204 for successful DELETE operations. Without this guard, `response.json()` on a 204 throws a parse error.

---

## 12. Shared Types — `types/index.ts`

**File: `apps/web/src/types/index.ts`**

Define only the types needed by Phase 0 (auth). Extend in later phases.

```typescript
// ─── Auth ────────────────────────────────────────────────────────────────────

export interface TokenResponse {
  access_token: string;
  token_type: "bearer";
}

// ─── API Error Shape (mirrors FastAPI HTTPException) ─────────────────────────

export interface ApiErrorBody {
  detail: string | ValidationErrorDetail[];
}

export interface ValidationErrorDetail {
  loc: (string | number)[];
  msg: string;
  type: string;
}

// ─── Stub types for future phases (placeholders only) ────────────────────────
// These are intentionally minimal — they will be expanded in Phase 1+.
// They exist here so import paths are stable across phases.

export type NodeType =
  | "Repository"
  | "Service"
  | "Database"
  | "Topic"
  | "ExternalSystem"
  | "CloudResource";

export type EdgeType =
  | "CALLS"
  | "USES_DB"
  | "PUBLISHES_TO"
  | "CONSUMES_FROM"
  | "USES_CLOUD_RESOURCE"
  | "DEPENDS_ON";

export type ScanStatus = "queued" | "running" | "succeeded" | "failed" | "partial";
```

---

## 13. Auth Feature — `features/auth/`

### `features/auth/useAuth.ts`

```typescript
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
```

**Gotcha — `useState` lazy initializer for `localStorage`:**
The state initializer `() => localStorage.getItem(TOKEN_KEY)` runs only once on mount. Do NOT write `useState(localStorage.getItem(TOKEN_KEY))` — that expression executes on every render (even though React ignores it after the first), which is a subtle performance footgun and may cause issues with SSR-compatible test environments.

### `features/auth/AuthGate.tsx`

```tsx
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
```

**Why `state={{ from: location }}`?**
After login, `LoginPage` can redirect back to the originally requested URL. This is the standard React Router v7 pattern for "redirect after login". The `replace` prop prevents the `/login` URL from being added to the browser history stack.

### `features/auth/LoginPage.tsx`

```tsx
import { useState, type FormEvent } from "react";
import { useNavigate, useLocation } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useAuth } from "./useAuth";
import { ApiError } from "@/lib/api";

interface LocationState {
  from?: { pathname: string };
}

export function LoginPage() {
  const [rawToken, setRawToken] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isPending, setIsPending] = useState(false);
  const { exchangeToken } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as LocationState)?.from?.pathname ?? "/scans";

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!rawToken.trim()) return;

    setIsPending(true);
    setError(null);

    try {
      await exchangeToken(rawToken.trim());
      navigate(from, { replace: true });
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.detail);
      } else {
        setError("Connection failed. Check that the API is reachable.");
      }
    } finally {
      setIsPending(false);
    }
  }

  return (
    <div className="flex min-h-svh items-center justify-center bg-background p-4">
      <Card className="w-full max-w-sm">
        <CardHeader>
          <CardTitle className="text-2xl">ArchLens</CardTitle>
          <CardDescription>
            Enter your Bitbucket personal access token to connect.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit} className="space-y-4">
            <Input
              id="token"
              type="password"
              placeholder="Bitbucket PAT"
              value={rawToken}
              onChange={(e) => setRawToken(e.target.value)}
              disabled={isPending}
              autoComplete="current-password"
            />
            {error && (
              <p role="alert" className="text-sm text-destructive">
                {error}
              </p>
            )}
            <Button type="submit" className="w-full" disabled={isPending || !rawToken.trim()}>
              {isPending ? "Connecting…" : "Connect"}
            </Button>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
```

**Why `min-h-svh` instead of `min-h-screen`?**
`svh` (small viewport height) is the correct unit for mobile browsers where the browser chrome shrinks/expands the visible area. `100vh` on mobile often causes content to hide under the bottom bar. Tailwind v4 includes `svh` utilities natively.

---

## 14. Router — `app/router.tsx`

**File: `apps/web/src/app/router.tsx`**

```tsx
import { createBrowserRouter, Navigate } from "react-router-dom";
import { AppLayout } from "@/components/layout/AppLayout";
import { AuthGate } from "@/features/auth/AuthGate";
import { LoginPage } from "@/features/auth/LoginPage";
import { ScansPage } from "@/pages/scans/ScansPage";
import { GraphPage } from "@/pages/graph/GraphPage";
import { SettingsPage } from "@/pages/settings/SettingsPage";

export const router = createBrowserRouter([
  {
    // Public route — no AuthGate
    path: "/login",
    element: <LoginPage />,
  },
  {
    // Authenticated layout route — ALL children require auth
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
```

**Why `createBrowserRouter` and NOT the React Router v7 framework/Vite plugin mode?**

React Router v7 ships in two modes:
- **Library mode** (`createBrowserRouter`) — identical to React Router v6, works with Vite, no file-based routing, no framework conventions. Import from `react-router-dom`. ✅ **This is what ArchLens uses.**
- **Framework mode** (`@react-router/dev` Vite plugin) — file-based routing, server rendering, loader/action conventions, requires vite plugin configuration. ❌ Not used here.

The framework mode requires a separate `@react-router/dev` dependency, a `routes.ts` file, and Vite plugin configuration. It's analogous to Next.js and introduces server-rendering complexity that is incompatible with the pure Vite SPA architecture decision.

**Route structure decisions:**

| Decision | Reason |
|---|---|
| `AuthGate` wraps the layout route, not each child | All authenticated pages share the check; one place to change the guard logic |
| `index: true` redirects to `/scans` | Root URL should resolve to something meaningful immediately |
| No nested `path: "scans/:id"` routes in Phase 0 | Placeholder pages only; specific routes added in Phase 1 |

---

## 15. Providers — `app/providers.tsx`

**File: `apps/web/src/app/providers.tsx`**

```tsx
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
 *
 * Note: RouterProvider from react-router-dom v7 already provides its own
 * React context. Do NOT wrap it in a BrowserRouter — that causes double-routing.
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
```

**Gotcha — `RouterProvider` vs `BrowserRouter`:**
When using `createBrowserRouter`, you render `<RouterProvider router={router} />` — NOT `<BrowserRouter>`. `BrowserRouter` is the legacy component-based API. Using both simultaneously creates two separate router contexts; `useNavigate` and `useLocation` hooks will read from the wrong context depending on component tree position.

**Gotcha — `Toaster` placement:**
shadcn's `Toaster` (which wraps Sonner) must be rendered at the top of the component tree, outside of route components, so it persists across navigation. Route transitions would unmount it if placed inside a route component.

---

## 16. Root Component — `app/App.tsx`

**File: `apps/web/src/app/App.tsx`**

```tsx
import { Providers } from "./providers";

/**
 * Root component. Thin wrapper — all provider composition is in providers.tsx.
 * This separation makes it easy to swap providers in tests.
 */
export function App() {
  return <Providers />;
}
```

The separation between `App.tsx` and `providers.tsx` is intentional: tests can import `Providers` with a custom `router` or `queryClient` without touching `App.tsx`, keeping the test API surface clean.

---

## 17. Layout Components — `components/layout/`

### `components/layout/AppLayout.tsx`

```tsx
import { Outlet } from "react-router-dom";
import {
  SidebarProvider,
  SidebarInset,
  SidebarTrigger,
} from "@/components/ui/sidebar";
import { AppSidebar } from "./AppSidebar";
import { AppBreadcrumb } from "./AppBreadcrumb";
import { Separator } from "@/components/ui/separator";

/**
 * Root layout for all authenticated pages.
 * Structure:
 *   SidebarProvider
 *   ├── AppSidebar (collapsible navigation)
 *   └── SidebarInset (main content area)
 *       ├── Header (trigger + breadcrumb)
 *       └── <Outlet /> (page content)
 */
export function AppLayout() {
  return (
    <SidebarProvider>
      <AppSidebar />
      <SidebarInset>
        <header className="flex h-16 shrink-0 items-center gap-2 border-b px-4">
          <SidebarTrigger className="-ml-1" />
          <Separator orientation="vertical" className="mr-2 h-4" />
          <AppBreadcrumb />
        </header>
        <main className="flex flex-1 flex-col gap-4 p-4">
          <Outlet />
        </main>
      </SidebarInset>
    </SidebarProvider>
  );
}
```

### `components/layout/AppSidebar.tsx`

```tsx
import { LayoutGrid, Network, Settings } from "lucide-react";
import { NavLink } from "react-router-dom";
import {
  Sidebar,
  SidebarContent,
  SidebarGroup,
  SidebarGroupLabel,
  SidebarGroupContent,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarHeader,
} from "@/components/ui/sidebar";

const navItems = [
  {
    title: "Scans",
    href: "/scans",
    icon: LayoutGrid,
  },
  {
    title: "Graph",
    href: "/graph",
    icon: Network,
  },
  {
    title: "Settings",
    href: "/settings",
    icon: Settings,
  },
] as const;

export function AppSidebar() {
  return (
    <Sidebar>
      <SidebarHeader className="px-4 py-3">
        <span className="text-lg font-semibold tracking-tight">ArchLens</span>
      </SidebarHeader>
      <SidebarContent>
        <SidebarGroup>
          <SidebarGroupLabel>Navigation</SidebarGroupLabel>
          <SidebarGroupContent>
            <SidebarMenu>
              {navItems.map((item) => (
                <SidebarMenuItem key={item.href}>
                  <NavLink to={item.href}>
                    {({ isActive }) => (
                      <SidebarMenuButton isActive={isActive} tooltip={item.title}>
                        <item.icon />
                        <span>{item.title}</span>
                      </SidebarMenuButton>
                    )}
                  </NavLink>
                </SidebarMenuItem>
              ))}
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>
      </SidebarContent>
    </Sidebar>
  );
}
```

**Why `NavLink` with render prop instead of `Link`?**
shadcn's `SidebarMenuButton` accepts an `isActive` prop to apply active state styling. `NavLink` from React Router provides the `isActive` boolean via its render-prop children. Using `Link` would require manually comparing `pathname` to `item.href`.

**Why `as const` on `navItems`?**
Makes the `href` types narrower (`"/scans"` instead of `string`), enabling TypeScript to catch typos in route paths at compile time.

### `components/layout/AppBreadcrumb.tsx`

```tsx
import { useMatches } from "react-router-dom";
import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from "@/components/ui/breadcrumb";
import { Fragment } from "react";

const routeLabels: Record<string, string> = {
  "/scans": "Scans",
  "/graph": "Graph",
  "/settings": "Settings",
};

export function AppBreadcrumb() {
  const matches = useMatches();
  // Filter to matches that have a known label (skip root "/" and layout routes)
  const crumbs = matches
    .filter((m) => m.pathname !== "/" && routeLabels[m.pathname])
    .map((m) => ({
      label: routeLabels[m.pathname] ?? m.pathname,
      href: m.pathname,
    }));

  if (crumbs.length === 0) return null;

  return (
    <Breadcrumb>
      <BreadcrumbList>
        {crumbs.map((crumb, index) => (
          <Fragment key={crumb.href}>
            {index > 0 && <BreadcrumbSeparator />}
            <BreadcrumbItem>
              {index === crumbs.length - 1 ? (
                <BreadcrumbPage>{crumb.label}</BreadcrumbPage>
              ) : (
                <BreadcrumbLink href={crumb.href}>{crumb.label}</BreadcrumbLink>
              )}
            </BreadcrumbItem>
          </Fragment>
        ))}
      </BreadcrumbList>
    </Breadcrumb>
  );
}
```

---

## 18. Placeholder Pages

Each page is a minimal scaffold. No data fetching, no real UI — just enough to verify routing works.

### `pages/scans/ScansPage.tsx`

```tsx
export function ScansPage() {
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-bold">Scans</h1>
        <p className="text-muted-foreground">
          Manage repository scans. Coming in Phase 1.
        </p>
      </div>
    </div>
  );
}
```

### `pages/graph/GraphPage.tsx`

```tsx
export function GraphPage() {
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-bold">Architecture Graph</h1>
        <p className="text-muted-foreground">
          Interactive dependency graph. Coming in Phase 2.
        </p>
      </div>
    </div>
  );
}
```

### `pages/settings/SettingsPage.tsx`

```tsx
export function SettingsPage() {
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-bold">Settings</h1>
        <p className="text-muted-foreground">
          Bitbucket connection and scan configuration. Coming in Phase 1.
        </p>
      </div>
    </div>
  );
}
```

---

## 19. Empty Folder Scaffolds (`.gitkeep`)

Git does not track empty directories. Create a `.gitkeep` file in each empty folder to preserve the intended structure:

```
apps/web/src/components/scans/.gitkeep
apps/web/src/components/graph/.gitkeep
apps/web/src/components/panels/.gitkeep
apps/web/src/components/common/.gitkeep
apps/web/src/features/scans/.gitkeep
apps/web/src/features/graph/.gitkeep
apps/web/src/features/edges/.gitkeep
apps/web/src/features/settings/.gitkeep
```

These are removed (replaced by real files) as each feature is built in later phases.

---

## 20. Test Setup File

**File: `apps/web/src/test/setup.ts`**

Already shown in Section 7. Additionally, add a global mock for `localStorage` since jsdom provides a working implementation but it doesn't reset between tests:

```typescript
import "@testing-library/jest-dom";
import { configure } from "@testing-library/react";

configure({ asyncUtilTimeout: 2000 });

// Reset localStorage between tests to prevent state leakage
beforeEach(() => {
  localStorage.clear();
});
```

---

## 21. Smoke Test

**File: `apps/web/src/test/smoke.test.tsx`**

This test verifies the full provider tree renders without crashing. It is the minimum viable test for Phase 0.

```tsx
import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router-dom";
import { QueryClientProvider } from "@tanstack/react-query";
import { QueryClient } from "@tanstack/react-query";
import { LoginPage } from "@/features/auth/LoginPage";

// Use a memory router for tests — no window.location dependency
function renderWithProviders(ui: React.ReactElement, initialEntries = ["/"]) {
  const testQueryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const router = createMemoryRouter(
    [{ path: "/", element: ui }],
    { initialEntries },
  );
  return render(
    <QueryClientProvider client={testQueryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
}

describe("LoginPage smoke test", () => {
  it("renders the connect form", () => {
    renderWithProviders(<LoginPage />);
    expect(screen.getByText("ArchLens")).toBeInTheDocument();
    expect(
      screen.getByPlaceholderText("Bitbucket PAT"),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /connect/i }),
    ).toBeInTheDocument();
  });

  it("disables the button when input is empty", () => {
    renderWithProviders(<LoginPage />);
    expect(screen.getByRole("button", { name: /connect/i })).toBeDisabled();
  });
});
```

**Why `createMemoryRouter` in tests?**
`createBrowserRouter` requires `window.location` which is fragile in jsdom (navigation doesn't truly work). `createMemoryRouter` provides full React Router context using an in-memory history stack — no DOM dependency, deterministic, and SSR-compatible. This is the [official React Router testing pattern](https://reactrouter.com/en/main/guides/testing).

**Why a separate `testQueryClient` per test?**
Sharing the singleton `queryClient` between tests causes cache state to leak between test cases. Each test gets a fresh `QueryClient` with `retry: false` to prevent async retry delays in tests.

---

## 22. Complete File Tree

```
apps/web/
├── public/
│   └── favicon.svg
├── src/
│   ├── app/
│   │   ├── App.tsx
│   │   ├── providers.tsx
│   │   └── router.tsx
│   ├── components/
│   │   ├── layout/
│   │   │   ├── AppBreadcrumb.tsx
│   │   │   ├── AppLayout.tsx
│   │   │   └── AppSidebar.tsx
│   │   ├── ui/                          ← generated by shadcn CLI (do not edit manually)
│   │   │   ├── breadcrumb.tsx
│   │   │   ├── button.tsx
│   │   │   ├── card.tsx
│   │   │   ├── input.tsx
│   │   │   ├── separator.tsx
│   │   │   ├── sidebar.tsx
│   │   │   ├── skeleton.tsx
│   │   │   └── sonner.tsx
│   │   ├── scans/.gitkeep
│   │   ├── graph/.gitkeep
│   │   ├── panels/.gitkeep
│   │   └── common/.gitkeep
│   ├── features/
│   │   ├── auth/
│   │   │   ├── AuthGate.tsx
│   │   │   ├── LoginPage.tsx
│   │   │   └── useAuth.ts
│   │   ├── scans/.gitkeep
│   │   ├── graph/.gitkeep
│   │   ├── edges/.gitkeep
│   │   └── settings/.gitkeep
│   ├── lib/
│   │   ├── api.ts
│   │   ├── query-client.ts
│   │   └── utils.ts                     ← generated by shadcn CLI
│   ├── pages/
│   │   ├── scans/
│   │   │   └── ScansPage.tsx
│   │   ├── graph/
│   │   │   └── GraphPage.tsx
│   │   └── settings/
│   │       └── SettingsPage.tsx
│   ├── test/
│   │   ├── setup.ts
│   │   └── smoke.test.tsx
│   ├── types/
│   │   └── index.ts
│   ├── index.css
│   └── main.tsx
├── components.json
├── eslint.config.mjs
├── index.html
├── package.json
├── tsconfig.app.json
├── tsconfig.json
├── tsconfig.node.json
├── vite.config.ts
└── vitest.config.ts
```

---

## 23. Gotchas and Pitfall Register

This section consolidates all known failure modes in one place for quick reference during implementation.

| # | Area | Gotcha | Fix |
|---|---|---|---|
| 1 | Tailwind v4 | `@tailwind base/components/utilities` directive does not exist in v4 | Use `@import "tailwindcss"` as the single import |
| 2 | Tailwind v4 | `tailwind.config.ts` is not used in v4 | All configuration goes in `src/index.css` via `@theme {}` |
| 3 | shadcn/ui | CSS variables must be in `H S% L%` format without `hsl()` wrapper | `--primary: 240 5.9% 10%` ✅, `--primary: hsl(240, 5.9%, 10%)` ❌ |
| 4 | shadcn/ui + Tailwind v4 | `components.json` `tailwind.config` field must be `""` for v4 | Non-empty value causes CLI to look for a nonexistent `tailwind.config.ts` |
| 5 | shadcn/ui | Do not manually edit files in `src/components/ui/` | Re-running `shadcn add` overwrites them. Extend via composition in `src/components/` |
| 6 | React Router v7 | `RouterProvider` and `BrowserRouter` must NOT be used together | Use only `RouterProvider` when using `createBrowserRouter` |
| 7 | React Router v7 | Framework mode (`@react-router/dev`) is a different product | Library mode (`react-router-dom`) is used here; do not install `@react-router/dev` |
| 8 | TanStack Query | Do not create `new QueryClient()` inside render | Create once at module level and export; React rerenders create new instances |
| 9 | TanStack Query | `@tanstack/react-query-devtools` renders nothing in production | Tree-shaken by Vite when `NODE_ENV=production`; safe to keep in `dependencies` |
| 10 | Vite proxy | Do not add a `rewrite` rule to the `/api` proxy | FastAPI expects `/api/v1/...` paths; rewriting strips the `/api` prefix and breaks routing |
| 11 | PostCSS | Do not create `postcss.config.js` or `postcss.config.ts` | `@tailwindcss/vite` handles PostCSS internally; a config file causes double-processing |
| 12 | Testing | Do not share `queryClient` singleton across tests | Create a fresh `QueryClient` per test file with `retry: false` |
| 13 | Testing | Use `createMemoryRouter` in tests, not `createBrowserRouter` | `createBrowserRouter` depends on `window.location` which is unreliable in jsdom |
| 14 | Testing | `jsdom` does not implement `localStorage` reset between tests | Add `localStorage.clear()` in `beforeEach` in `setup.ts` |
| 15 | Auth | `useState(localStorage.getItem(KEY))` runs on every render | Use lazy initializer: `useState(() => localStorage.getItem(KEY))` |
| 16 | Auth | `<Navigate>` must use `replace` to prevent `/login` appearing in history | `<Navigate to="/login" replace />` |
| 17 | TypeScript | `noUnusedLocals: true` will fail on empty placeholder files | Ensure placeholder pages export at least one named export |
| 18 | ESLint | `recommendedTypeChecked` requires `parserOptions.project` | Set `project: ["./tsconfig.app.json"]` in `languageOptions.parserOptions` |
| 19 | Vitest | Vitest and Vite share plugin registration — do not add `tailwindcss()` to `vitest.config.ts` | Tailwind has no effect in jsdom; add only `react()` plugin to vitest config |
| 20 | pnpm | `apps/api` is NOT a pnpm workspace package | `pnpm-workspace.yaml` lists only `apps/web` and `packages/api-client` |
