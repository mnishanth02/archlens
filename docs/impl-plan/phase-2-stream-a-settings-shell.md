# Phase 2 — Stream A: Settings Page & App Shell Polish

> **Phase**: 2 (Frontend Core)
> **Stream**: A — Settings page + app shell polish
> **Model used for planning**: GPT-5.4
> **Source of truth**: `docs/impl-plan/phase-2-overview.md` §5, §7, §8 and `docs/development-plan.md` §5, §9, §10

---

## 0. Scope

This stream delivers the first fully functional frontend settings experience for ArchLens and closes
the remaining polish gaps in the authenticated application shell.

1. **Bitbucket settings page** that loads the persisted configuration, masks the existing PAT, lets
   the user edit `base_url`, `username`, `pat`, and `verify_ssl`, and saves changes through the
   existing backend endpoints.
2. **Connection test flow** that uses the current unsaved form values, returns success/failure
   inline, and never persists transient test input.
3. **Empty-state handling** for first-run setups where `GET /api/v1/settings/bitbucket` returns
   `404`.
4. **App shell verification** that confirms sidebar active-state behavior and breadcrumb generation
   already satisfy the stream goals, with only minimal layout refinements if real UI testing exposes
   spacing or wrapping issues.
5. **Practical extension point** for scan schedule configuration, while explicitly not inventing a
   new frontend persistence path until a schedule API contract exists in the shared Phase 2 types.

### 0.1 Goals

1. Make `/settings` production-usable for a first real Bitbucket DC connection.
2. Keep the implementation aligned with the Phase 2 TanStack Query patterns instead of ad-hoc
   `useEffect` fetch logic.
3. Preserve safe PAT behavior:
   - never show the real secret after load
   - do not require re-entering it for ordinary saves
   - do require a real PAT for connection testing
4. Keep UX simple and predictable: toast for save success/failure, inline alert for test results,
   inline field errors for validation failures.
5. Avoid unnecessary shell churn: verify `NavLink` active state and dynamic breadcrumbs before
   changing layout code.

---

## 1. Pre-requisites

This stream assumes the cross-cutting Phase 2 foundation has landed first.

- Phase 2 entry criteria from `phase-2-overview.md` must already be true, especially:
  - frontend scaffold builds and tests pass
  - shared types and query conventions are available
  - shadcn/ui install step has completed
- The following UI components must already exist in `src/components/ui/` from the cross-cutting
  step:
  - `form.tsx`
  - `switch.tsx`
  - `alert.tsx`
  - `badge.tsx`
  - `label.tsx`
- Any peer dependencies introduced by `npx shadcn@latest add form switch alert badge label` must be
  committed before this stream starts. In practice that means `react-hook-form` must be present in
  `apps/web/package.json` if the generated `form.tsx` depends on it.
- `src/types/index.ts` must already expose the shared settings types used below:

```typescript
export interface BitbucketConfigRead {
  base_url: string;
  username: string;
  pat_masked: string;
  verify_ssl: boolean;
}

export interface BitbucketConfigUpdate {
  base_url: string;
  username: string;
  pat?: string;
  verify_ssl?: boolean;
}

export interface BitbucketTestResponse {
  success: boolean;
  server_version?: string;
  error?: string;
}
```

- No schedule API is currently in the provided backend contract. The optional cron field is therefore
  a documented follow-up only, unless a cross-cutting settings schedule contract lands before Stream
  A implementation begins.

---

## 2. File Inventory

```text
apps/web/src/
├── components/
│   └── settings/
│       ├── BitbucketConfigForm.tsx      ← NEW
│       └── ConnectionTestButton.tsx     ← NEW
├── features/
│   └── settings/
│       ├── queries.ts                   ← NEW
│       ├── mutations.ts                 ← NEW
│       └── hooks.ts                     ← NEW
├── pages/settings/
│   └── SettingsPage.tsx                 ← MODIFIED
└── test/
    └── settings.test.tsx                ← NEW
```

### New files

1. `src/features/settings/queries.ts` — query key factory and `queryOptions()` wrappers for reading
   the Bitbucket settings record.
2. `src/features/settings/mutations.ts` — save and test-connection TanStack mutations with toast and
   cache invalidation behavior.
3. `src/features/settings/hooks.ts` — convenience hooks that keep page/component imports small and
   consistent.
4. `src/components/settings/BitbucketConfigForm.tsx` — the primary settings UI with shadcn form
   wiring, inline validation, and PAT-preservation semantics.
5. `src/components/settings/ConnectionTestButton.tsx` — button + inline status surface for
   `POST /api/v1/settings/bitbucket/test`.
6. `src/test/settings.test.tsx` — focused Settings page tests using Vitest and Testing Library.

### Modified files

1. `src/pages/settings/SettingsPage.tsx` — replace the placeholder copy with the real page
   composition and load states.

### Verified existing files (no change expected unless verification fails)

1. `src/components/layout/AppSidebar.tsx` — active state is already implemented with `NavLink` and
   `SidebarMenuButton isActive={isActive}`.
2. `src/components/layout/AppBreadcrumb.tsx` — breadcrumb already derives labels from `useMatches()`
   and route pathnames.
3. `src/components/layout/AppLayout.tsx` — only refine spacing or header wrapping if the settings
   card reveals a layout issue during browser validation.

---

## 3. Query Layer (`src/features/settings/queries.ts`)

`queries.ts` defines the source of truth for reading Bitbucket settings from the backend.

### 3.1 Exact imports and exports

```typescript
import { queryOptions } from "@tanstack/react-query";
import { ApiError, api } from "@/lib/api";
import type { BitbucketConfigRead } from "@/types";
```

Exports:

```typescript
export const settingsKeys = {
  all: ["settings"] as const,
  bitbucket: () => [...settingsKeys.all, "bitbucket"] as const,
};

export const bitbucketSettingsQuery = () =>
  queryOptions({
    queryKey: settingsKeys.bitbucket(),
    queryFn: async (): Promise<BitbucketConfigRead | null> => {
      try {
        return await api.get<BitbucketConfigRead>("/api/v1/settings/bitbucket");
      } catch (error) {
        if (error instanceof ApiError && error.status === 404) {
          return null;
        }
        throw error;
      }
    },
  });
```

### 3.2 Why the query returns `BitbucketConfigRead | null`

Treating `404` as `null` is the cleanest way to satisfy the product requirement that “no saved
config yet” is an empty form, not an error screen.

Rules:

1. `404` means first-run state → return `null`.
2. Any other error bubbles up to the page so the UI can show a retryable load failure.
3. Do not encode placeholder PAT values into query data; only return the backend payload as-is.

### 3.3 TypeScript pattern

The rest of the stream must import `bitbucketSettingsQuery()` instead of reconstructing query keys or
paths by hand. That keeps invalidation, tests, and page wiring consistent with the Phase 2 pattern.

---

## 4. Mutation Layer (`src/features/settings/mutations.ts`)

`mutations.ts` centralizes all write behavior for Stream A.

### 4.1 Exact imports

```typescript
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { ApiError, api } from "@/lib/api";
import { settingsKeys } from "@/features/settings/queries";
import type {
  BitbucketConfigRead,
  BitbucketConfigUpdate,
  BitbucketTestResponse,
} from "@/types";
```

### 4.2 `useSaveSettings`

Export:

```typescript
export function useSaveSettings() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (body: BitbucketConfigUpdate) =>
      api.put<BitbucketConfigRead>("/api/v1/settings/bitbucket", body),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: settingsKeys.bitbucket() });
      toast.success("Settings saved");
    },
    onError: (error) => {
      if (error instanceof ApiError) {
        toast.error(typeof error.detail === "string" ? error.detail : "Failed to save settings");
        return;
      }
      toast.error("Failed to save settings");
    },
  });
}
```

Behavior requirements:

1. Invalidate `settingsKeys.bitbucket()` after a successful save so a subsequent page visit reflects
   the saved masked PAT.
2. Leave validation-detail parsing to the form component; the mutation should not consume structured
   field errors.
3. Use toast for save feedback only.

### 4.3 `useTestConnection`

Export:

```typescript
export function useTestConnection() {
  return useMutation({
    mutationFn: (body: {
      base_url: string;
      username: string;
      pat: string;
      verify_ssl?: boolean;
    }) => api.post<BitbucketTestResponse>("/api/v1/settings/bitbucket/test", body),
  });
}
```

Rules:

1. No toast on success or failure.
2. No cache invalidation.
3. Test uses unsaved current form values only.
4. The returned mutation state is rendered inline by `ConnectionTestButton`.

---

## 5. Convenience Hooks (`src/features/settings/hooks.ts`)

`hooks.ts` keeps component imports concise and standardizes the public API of this feature.

### 5.1 Exact imports

```typescript
import { useQuery } from "@tanstack/react-query";
import { useSaveSettings, useTestConnection } from "@/features/settings/mutations";
import { bitbucketSettingsQuery } from "@/features/settings/queries";
```

### 5.2 Exports

```typescript
export function useBitbucketSettings() {
  return useQuery(bitbucketSettingsQuery());
}

export { useSaveSettings, useTestConnection };
```

This file stays intentionally thin. Do not add a second abstraction layer unless a later stream needs
derived selectors.

---

## 6. Bitbucket Settings Form (`src/components/settings/BitbucketConfigForm.tsx`)

This component owns the form state, submit behavior, inline validation mapping, and connection-test
integration.

### 6.1 Exact imports

```typescript
import { useEffect, useMemo, useState } from "react";
import { useForm } from "react-hook-form";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Form,
  FormControl,
  FormDescription,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Label } from "@/components/ui/label";
import { ApiError } from "@/lib/api";
import { ConnectionTestButton } from "@/components/settings/ConnectionTestButton";
import { useSaveSettings } from "@/features/settings/hooks";
import type { BitbucketConfigRead, BitbucketConfigUpdate, ValidationErrorDetail } from "@/types";
```

### 6.2 Local form type

Use a UI-specific form type rather than binding the form directly to the save payload:

```typescript
interface BitbucketConfigFormValues {
  base_url: string;
  username: string;
  pat: string;
  verify_ssl: boolean;
}
```

Props:

```typescript
interface BitbucketConfigFormProps {
  initialConfig: BitbucketConfigRead | null;
}
```

### 6.3 Component structure

The rendered structure should be:

```tsx
<Card>
  <CardHeader>
    <div className="flex items-start justify-between gap-3">
      <div>
        <CardTitle>Bitbucket Data Center Connection</CardTitle>
        <CardDescription>
          Configure the Bitbucket Data Center host ArchLens uses for repository discovery and scans.
        </CardDescription>
      </div>
      <Badge variant={initialConfig ? "secondary" : "outline"}>
        {initialConfig ? "Saved configuration" : "Not configured"}
      </Badge>
    </div>
  </CardHeader>
  <CardContent className="space-y-6">
    {!initialConfig && (
      <Alert>
        <AlertTitle>No saved configuration yet</AlertTitle>
        <AlertDescription>
          Enter the Bitbucket base URL, username, and PAT to connect ArchLens to Bitbucket Data Center.
        </AlertDescription>
      </Alert>
    )}

    <Form {...form}>
      <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-6">
        <!-- base_url field -->
        <!-- username field -->
        <!-- pat field -->
        <!-- verify_ssl switch row -->
        <!-- connection test area -->
        <!-- save button -->
      </form>
    </Form>
  </CardContent>
</Card>
```

### 6.4 Field behavior

#### `base_url`

- `Input`
- required
- trim on submit
- placeholder: `https://bitbucket.example.com`
- validation message: “Base URL is required”

#### `username`

- `Input`
- required
- trim on submit
- validation message: “Username is required”

#### `pat`

- `Input type="password"`
- optional for save when an existing config already has a stored PAT
- placeholder should be:
  - `initialConfig?.pat_masked` when present
  - otherwise `Enter personal access token`
- show a `Badge` or short description when a stored PAT exists, e.g. “Existing PAT configured”
- do not prefill the actual input value with the masked string

#### `verify_ssl`

- `Switch`
- default `true` for the empty state
- when loading existing config, reset to `initialConfig.verify_ssl`
- render with an adjacent `Label` and short description about self-signed environments

### 6.5 Form initialization and reset

Use `useMemo()` to compute defaults and `useEffect()` + `form.reset()` when query data arrives:

```typescript
const defaultValues = useMemo<BitbucketConfigFormValues>(
  () => ({
    base_url: initialConfig?.base_url ?? "",
    username: initialConfig?.username ?? "",
    pat: "",
    verify_ssl: initialConfig?.verify_ssl ?? true,
  }),
  [initialConfig],
);
```

This guarantees:

1. first render with `404` → empty values
2. saved config load → populated base URL, username, verify_ssl
3. PAT input remains blank even when `pat_masked` exists

### 6.6 Save payload construction

The save handler must intentionally omit `pat` when unchanged:

```typescript
const payload: BitbucketConfigUpdate = {
  base_url: values.base_url.trim(),
  username: values.username.trim(),
  verify_ssl: values.verify_ssl,
};

const nextPat = values.pat.trim();
if (nextPat.length > 0) {
  payload.pat = nextPat;
}
```

Rules:

1. Never send `pat: ""`.
2. Never send `pat: initialConfig.pat_masked`.
3. After a successful save, call `form.reset()` with:
   - current `base_url`
   - current `username`
   - blank `pat`
   - saved `verify_ssl`
4. Let the invalidated query refresh the masked placeholder from the backend.

### 6.7 Inline validation mapping for `400`

`ApiError.body` may contain `detail: ValidationErrorDetail[]`. Map those to form fields:

```typescript
function applyValidationErrors(details: ValidationErrorDetail[]) {
  details.forEach((detail) => {
    const field = detail.loc.at(-1);
    if (
      field === "base_url" ||
      field === "username" ||
      field === "pat" ||
      field === "verify_ssl"
    ) {
      form.setError(field, { type: "server", message: detail.msg });
    }
  });
}
```

If the backend returns a non-field validation failure, show a generic save toast and keep the form
dirty state unchanged.

### 6.8 Connection test integration

Render `ConnectionTestButton` inside the form action area and pass the current watched values:

```tsx
<ConnectionTestButton
  values={{
    base_url: watch("base_url"),
    username: watch("username"),
    pat: watch("pat"),
    verify_ssl: watch("verify_ssl"),
  }}
/>
```

Keep the action row simple:

```tsx
<div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
  <ConnectionTestButton ... />
  <Button type="submit" disabled={saveMutation.isPending}>
    {saveMutation.isPending ? "Saving..." : "Save settings"}
  </Button>
</div>
```

### 6.9 Optional schedule field

Do **not** add a persisted cron input in this stream unless a dedicated schedule API contract appears
before coding starts. A stray uncontrolled input with no backend support would confuse users and
expand the test matrix without a working save path.

---

## 7. Connection Test Button (`src/components/settings/ConnectionTestButton.tsx`)

This component is intentionally narrow: it owns only the test action and inline result rendering.

### 7.1 Exact imports

```typescript
import { LoaderCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { useTestConnection } from "@/features/settings/hooks";
```

### 7.2 Props contract

```typescript
interface ConnectionTestButtonProps {
  values: {
    base_url: string;
    username: string;
    pat: string;
    verify_ssl: boolean;
  };
}
```

### 7.3 Internal state shape

Use local presentational state instead of pushing this into React Query cache:

```typescript
type TestResult =
  | { status: "idle" }
  | { status: "success"; serverVersion?: string }
  | { status: "error"; message: string };
```

### 7.4 Button behavior

Disable the button when any required field is blank after trimming:

```typescript
const isDisabled =
  values.base_url.trim() === "" ||
  values.username.trim() === "" ||
  values.pat.trim() === "";
```

On click:

1. clear the previous result to avoid stale messages during retest
2. call `mutateAsync()` with current values
3. success response:
   - `success === true` → green success alert
   - message includes `server_version` when present
4. failure response:
   - if the API returns `{ success: false, error }`, show inline error alert
   - if the request throws, show generic inline error text such as “Failed to reach Bitbucket”

### 7.5 Render structure

```tsx
<div className="space-y-3">
  <Button type="button" variant="outline" disabled={isDisabled || isPending} onClick={handleTest}>
    {isPending ? <LoaderCircle className="animate-spin" /> : null}
    {isPending ? "Testing..." : "Test connection"}
  </Button>

  {result.status === "success" && (
    <Alert className="transition-opacity">
      <AlertTitle>Connection successful</AlertTitle>
      <AlertDescription>Connected to Bitbucket {result.serverVersion ?? "server"}.</AlertDescription>
    </Alert>
  )}

  {result.status === "error" && (
    <Alert variant="destructive" className="transition-opacity">
      <AlertTitle>Connection failed</AlertTitle>
      <AlertDescription>{result.message}</AlertDescription>
    </Alert>
  )}
</div>
```

Use only inline fade classes (`transition-opacity`) per the Phase 2 animation rules.

---

## 8. Settings Page Composition (`src/pages/settings/SettingsPage.tsx`)

`SettingsPage.tsx` becomes the orchestration layer for page header, query state handling, and final
composition.

### 8.1 Exact imports

```typescript
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import { BitbucketConfigForm } from "@/components/settings/BitbucketConfigForm";
import { useBitbucketSettings } from "@/features/settings/hooks";
```

### 8.2 Page structure

```tsx
export function SettingsPage() {
  const settingsQuery = useBitbucketSettings();

  return (
    <div className="space-y-6">
      <div className="space-y-1">
        <h1 className="text-2xl font-bold tracking-tight">Settings</h1>
        <p className="text-muted-foreground">
          Manage Bitbucket connectivity and related application configuration.
        </p>
      </div>

      {settingsQuery.isPending ? (
        <div className="space-y-4">
          <Skeleton className="h-8 w-72" />
          <Skeleton className="h-64 w-full" />
        </div>
      ) : settingsQuery.isError ? (
        <Alert variant="destructive">
          <AlertTitle>Unable to load settings</AlertTitle>
          <AlertDescription>
            Refresh the page and try again. If the problem persists, verify the API is reachable.
          </AlertDescription>
        </Alert>
      ) : (
        <BitbucketConfigForm initialConfig={settingsQuery.data ?? null} />
      )}
    </div>
  );
}
```

### 8.3 Responsibilities

`SettingsPage` should:

1. own load-state rendering only
2. delegate all form behavior to `BitbucketConfigForm`
3. treat `null` query data as valid empty state
4. avoid duplicating mutation or validation logic

---

## 9. App Shell Polish Verification

This stream includes shell polish, but the current code already covers the two explicit requirements.

### 9.1 Sidebar active state verification

Current implementation in `AppSidebar.tsx`:

```tsx
<NavLink to={item.href}>
  {({ isActive }) => (
    <SidebarMenuButton isActive={isActive} tooltip={item.title}>
      <item.icon />
      <span>{item.title}</span>
    </SidebarMenuButton>
  )}
</NavLink>
```

Conclusion: the active state requirement is already satisfied. Stream A should verify this in the
browser and leave the file untouched unless a nested-route edge case appears.

### 9.2 Breadcrumb verification

Current implementation in `AppBreadcrumb.tsx` already uses `useMatches()` and a pathname-to-label
map. For the current route set (`/scans`, `/graph`, `/settings`) this is sufficient and dynamic.

Conclusion: no structural rewrite is needed in this stream.

### 9.3 Allowed refinements

Only make shell changes if the Settings page reveals a concrete UI defect, such as:

1. breadcrumb wrapping awkwardly on smaller widths
2. header spacing feeling cramped next to the sidebar trigger
3. main content width making the settings card unreadably wide

If refinement is needed, keep it minimal and local to `AppLayout.tsx` classes. Do not introduce new
route metadata or navigation abstractions in this stream.

---

## 10. Error Handling

### 10.1 Load-time behavior

- `GET /api/v1/settings/bitbucket` `404` → return `null` from the query and render the empty form
- other GET failures → page-level destructive alert

### 10.2 Save-time behavior

- `400` / validation errors:
  - map field-level messages inline with `form.setError()`
  - keep dirty input intact
- `401` / `403`:
  - show toast error from the mutation
  - rely on broader auth flow for session handling; do not special-case logout here
- network / unexpected errors:
  - toast `"Failed to save settings"`

### 10.3 Test-connection behavior

- validation preconditions are enforced client-side by disabling the button
- API or upstream connection failure renders an inline destructive alert
- no toast for test result success or failure
- retesting clears the prior alert before showing a fresh result

### 10.4 Secret-handling rules

1. Never place `pat_masked` into form state as if it were a real PAT.
2. Never echo the PAT back into alerts or toasts.
3. Never log save/test payloads in the browser console during development.

---

## 11. Testing Strategy

Tests live in `src/test/settings.test.tsx` and use Vitest + Testing Library with the `api` module
mocked directly.

### 11.1 Test harness

Recommended imports:

```typescript
import { describe, it, expect, beforeEach, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { SettingsPage } from "@/pages/settings/SettingsPage";
import { api, ApiError } from "@/lib/api";
```

Mock modules:

```typescript
vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    api: {
      get: vi.fn(),
      put: vi.fn(),
      post: vi.fn(),
    },
  };
});

vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
  },
}));
```

Each test should create a fresh `QueryClient` with retries disabled.

### 11.2 Named test cases

1. **`renders empty form when no settings exist (404)`**
   - mock `api.get` to reject with `new ApiError(404, "Not found", { detail: "Not found" })`
   - verify the form renders with empty base URL and username inputs
   - verify the instructional alert appears

2. **`renders form with existing settings`**
   - mock GET success with `base_url`, `username`, `pat_masked`, `verify_ssl`
   - verify text inputs are populated
   - verify PAT input is empty but shows the masked placeholder
   - verify switch state reflects `verify_ssl`

3. **`saves settings and shows success toast`**
   - load empty or existing state
   - fill base URL, username, PAT, toggle SSL as needed
   - submit
   - verify `api.put` receives the exact save payload
   - verify `toast.success("Settings saved")`

4. **`shows error toast on save failure`**
   - mock PUT rejection
   - submit valid form data
   - verify `toast.error(...)`

5. **`tests connection successfully`**
   - fill base URL, username, and PAT
   - mock `api.post` success with `{ success: true, server_version: "9.2.1" }`
   - click `Test connection`
   - verify inline success alert content

6. **`shows connection test error`**
   - mock `api.post` with `{ success: false, error: "Invalid credentials" }` or thrown error
   - verify destructive inline alert renders

7. **`does not send PAT when unchanged`**
   - load existing settings with `pat_masked`
   - do not type into the PAT input
   - submit
   - verify `api.put` payload omits `pat`

8. **`disables test button when fields empty`**
   - render empty form
   - verify the button is disabled initially
   - verify it remains disabled until all three required values are present

### 11.3 Additional assertions worth keeping

- verify validation detail arrays from PUT map to visible field messages
- verify the success alert is replaced when the user re-runs a connection test
- verify `verify_ssl` defaults to `true` when the settings query returns `null`

### 11.4 Commands

For this documentation-driven stream, the expected implementation checks are:

```bash
pnpm web:lint
pnpm --filter @archlens/web exec tsc -b --noEmit
pnpm web:test
```

---

## 12. Implementation Order

Implement this stream in the following order with no parallel code edits inside the feature:

1. **Create `src/features/settings/queries.ts`**
   - add `settingsKeys`
   - add `bitbucketSettingsQuery()`
   - bake `404` → `null` handling into the query function

2. **Create `src/features/settings/mutations.ts`**
   - add `useSaveSettings()`
   - add `useTestConnection()`
   - wire toast and cache invalidation behavior

3. **Create `src/features/settings/hooks.ts`**
   - add `useBitbucketSettings()`
   - re-export the two mutations for feature-local imports

4. **Create `src/components/settings/BitbucketConfigForm.tsx`**
   - build the card
   - wire `react-hook-form`
   - implement save payload construction
   - implement server validation mapping

5. **Create `src/components/settings/ConnectionTestButton.tsx`**
   - accept current form values as props
   - disable when required values are blank
   - render success/error alert states inline

6. **Modify `src/pages/settings/SettingsPage.tsx`**
   - replace placeholder page copy
   - add query loading/error states
   - compose `BitbucketConfigForm`
   - verify shell behavior in-browser and only refine layout classes if a concrete issue is found

7. **Create `src/test/settings.test.tsx`**
   - add the eight named tests above
   - keep mocks at the module boundary (`api`, `sonner`)

8. **Run verification**
   - `pnpm web:lint`
   - `pnpm --filter @archlens/web exec tsc -b --noEmit`
   - `pnpm web:test`

---

## 13. Gotchas and Pitfall Register

| # | Gotcha | Why it matters | Mitigation |
|---|---|---|---|
| 1 | `404` from GET is a valid empty state | Treating it as a hard error would break first-run onboarding | Catch `ApiError` `404` in the query and return `null` |
| 2 | Masked PAT is not a real credential | Reusing `pat_masked` in a test call would always fail and risks bad payloads | Keep PAT input blank; use masked value as placeholder only |
| 3 | Save and test have different PAT rules | Save may omit PAT, but test requires a real PAT every time | Build save payload conditionally; disable test until PAT input is non-empty |
| 4 | shadcn `form` may introduce `react-hook-form` dependency | The generated UI component can compile-fail if peer deps were not committed | Make cross-cutting component install a hard prerequisite |
| 5 | Validation errors may come back as arrays, not strings | A generic toast would hide which field is wrong | Parse `ValidationErrorDetail[]` and map to `form.setError()` |
| 6 | Query invalidation can leave stale masked placeholders if reset incorrectly | A successful save could still show old UI state until refetch completes | Reset PAT to blank locally and let the refetched query supply the masked placeholder |
| 7 | Shell polish can turn into unnecessary refactor work | Stream A does not need new route metadata or nav architecture | Verify current sidebar/breadcrumb behavior first; only make class-level refinements if required |
| 8 | Optional scan schedule input is unsupported by the current API contract | A non-functional cron field would mislead users and complicate tests | Defer schedule UI until a real schedule endpoint/type exists |

