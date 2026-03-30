# Phase 3 Stream A — OpenAPI Cleanup + Client Generation

> **Phase**: 3 (Integration and Contracts)
> **Stream**: A — OpenAPI cleanup and typed client generation
> **Model used for planning**: GPT-5.4
> **Source of truth**: `docs/development-plan.md` §5 (Phase 3), §8 (API Contract)

---

## 1. Scope & Goals

- Emit a stable, committed OpenAPI document at `packages/api-client/openapi.json` from the FastAPI app, with predictable tags and operation IDs.
- Clean up route metadata so all JSON endpoints are codegen-friendly and non-JSON streaming endpoints are modeled intentionally.
- Populate `packages/api-client` with generated schema types plus a minimal `openapi-fetch` client wrapper and auth middleware.
- Add repo-local scripts that let Stream B consume the package and let Stream C wire drift detection into CI without redesigning the workflow.
- Out of scope for this stream: migrating `apps/web/src/lib/api.ts` consumers, replacing SSE handling, or building the CI job itself.

## 2. Prerequisites

- Phase 1 and Phase 2 endpoints are functionally stable enough that endpoint names and payload shapes are not expected to churn every day.
- `apps/api/src/archlens/main.py` continues to expose `create_app() -> FastAPI`, because the export script will import and use that factory.
- All response DTOs remain in `apps/api/src/archlens/schemas/` and stay compatible with FastAPI OpenAPI generation.
- Root workspace tooling remains pnpm-based for `apps/web` and `packages/api-client`; Python tooling remains local to `apps/api`.
- Stream B agrees to consume generated JSON endpoints first and to leave SSE plus file-download helpers as manual adapters where needed.

## 3. File Inventory

### New files

- `apps/api/src/archlens/scripts/__init__.py`
- `apps/api/src/archlens/scripts/export_openapi.py`
- `packages/api-client/openapi.json`
- `packages/api-client/src/schema.d.ts`
- `packages/api-client/src/client.ts`
- `packages/api-client/src/middleware.ts`
- `apps/api/tests/unit/test_openapi_schema.py`

### Modified files

- `apps/api/src/archlens/main.py`
- `apps/api/src/archlens/api/routes/health.py`
- `apps/api/src/archlens/api/routes/settings.py`
- `apps/api/src/archlens/api/routes/bitbucket.py`
- `apps/api/src/archlens/api/routes/scans.py`
- `apps/api/src/archlens/api/routes/graph.py`
- `packages/api-client/package.json`
- `packages/api-client/tsconfig.json`
- `packages/api-client/src/index.ts`
- `package.json`

### Verified existing files (no change expected)

- `apps/api/src/archlens/schemas/common.py`
- `apps/api/src/archlens/schemas/settings.py`
- `apps/api/src/archlens/schemas/scans.py`
- `apps/api/src/archlens/schemas/graph.py`
- `apps/web/src/lib/api.ts` (owned by Stream B for migration)
- `.github/workflows/ci.yml` (owned by Stream C for drift enforcement)

## 4. FastAPI OpenAPI Configuration

### 4.1 Custom operation ID generation

Use a global generator for sane defaults, but still set explicit `operation_id=` on every current public route so contract names never drift because of Python function renames.

**Target file:** `apps/api/src/archlens/main.py`

```python
from __future__ import annotations

import re
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.routing import APIRoute

from archlens.api.routes.bitbucket import router as bitbucket_router
from archlens.api.routes.graph import router as graph_router
from archlens.api.routes.health import router as health_router
from archlens.api.routes.scans import router as scans_router
from archlens.api.routes.settings import router as settings_router
from archlens.core.config import get_settings
from archlens.core.db import SessionLocal, dispose_engine
from archlens.core.logging import configure_logging, get_logger, request_id_context
from archlens.services.bitbucket import bootstrap_bitbucket_settings

OPENAPI_TAGS = [
    {"name": "health", "description": "Process and readiness checks"},
    {"name": "auth", "description": "Token validation and current-user lookup"},
    {"name": "settings", "description": "Bitbucket configuration management"},
    {"name": "bitbucket", "description": "Bitbucket catalog lookups"},
    {"name": "scans", "description": "Scan lifecycle operations"},
    {"name": "nodes", "description": "Node search and lookup"},
    {"name": "edges", "description": "Edge search and curation"},
    {"name": "graph", "description": "Subgraph queries"},
    {"name": "export", "description": "Graph export downloads"},
]


def generate_operation_id(route: APIRoute) -> str:
    tag = route.tags[0] if route.tags else "default"
    normalized_tag = re.sub(r"[^a-z0-9]+", "-", tag.lower()).strip("-")
    normalized_name = re.sub(r"[^a-z0-9]+", "-", route.name.lower()).strip("-")
    return f"{normalized_tag}-{normalized_name}"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings.log_level)
    logger = get_logger(__name__)

    logger.info("app_starting")
    _ = settings
    async with SessionLocal() as session:
        await bootstrap_bitbucket_settings(session)
    yield
    logger.info("app_stopping")
    await dispose_engine()


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="ArchLens API",
        version="0.1.0",
        lifespan=lifespan,
        openapi_tags=OPENAPI_TAGS,
        generate_unique_id_function=generate_operation_id,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allow_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"],
    )

    @app.middleware("http")
    async def add_request_id(request: Request, call_next) -> Response:  # type: ignore[no-untyped-def]
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        token = request_id_context.set(request_id)
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            request_id_context.reset(token)

    app.include_router(health_router, prefix="/api/v1")
    app.include_router(settings_router, prefix="/api/v1")
    app.include_router(bitbucket_router, prefix="/api/v1")
    app.include_router(scans_router, prefix="/api/v1")
    app.include_router(graph_router, prefix="/api/v1")

    return app


app = create_app()
```

**Naming convention**

- Final contract names should follow `<primary-tag>-<action>` or `<primary-tag>-<resource-action>`.
- All 25 current endpoints should set explicit `operation_id=` values from §6.
- The generator remains the fallback for future routes and keeps accidental omissions readable in development.

### 4.2 Tag cleanup

FastAPI codegen is cleaner when each operation has exactly one primary tag.

**Decision**

- Keep router-level tags only for route files that are already single-purpose: `settings.py`, `bitbucket.py`, and `scans.py`.
- Move `health.py` and `graph.py` to route-level tags because each file serves multiple logical groups.
- Do **not** keep `graph.py` on `tags=["graph", "nodes", "edges", "export"]`; each decorator must declare one tag only.

**Target shape for `apps/api/src/archlens/api/routes/health.py`:**

```python
router = APIRouter()


@router.get(
    "/health/live",
    tags=["health"],
    operation_id="health-live",
    response_model=HealthLiveResponse,
)
async def health_live() -> HealthLiveResponse:
    return HealthLiveResponse(status="ok")


@router.get(
    "/health/ready",
    tags=["health"],
    operation_id="health-ready",
    response_model=HealthReadyResponse,
)
async def health_ready(
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> HealthReadyResponse | JSONResponse:
    ...


@router.post(
    "/auth/token",
    tags=["auth"],
    operation_id="auth-token",
    response_model=AuthTokenResponse,
)
async def auth_token(payload: AuthTokenRequest) -> AuthTokenResponse:
    ...


@router.get(
    "/auth/me",
    tags=["auth"],
    operation_id="auth-me",
    response_model=AuthMeResponse,
)
async def auth_me(
    subject: str = Depends(get_current_user),
) -> AuthMeResponse:
    ...
```

**Target shape for `apps/api/src/archlens/api/routes/graph.py`:**

```python
router = APIRouter()


@router.get("/nodes", tags=["nodes"], operation_id="nodes-list", response_model=NodeListResponse)
async def list_nodes(...) -> NodeListResponse:
    ...


@router.get(
    "/nodes/{node_id}",
    tags=["nodes"],
    operation_id="nodes-get",
    response_model=NodeDetail,
)
async def get_node(...) -> NodeDetail | JSONResponse:
    ...


@router.get(
    "/nodes/{node_id}/neighbors",
    tags=["nodes"],
    operation_id="nodes-neighbors",
    response_model=NeighborResponse,
)
async def get_neighbors(...) -> NeighborResponse | JSONResponse:
    ...


@router.get("/edges", tags=["edges"], operation_id="edges-list", response_model=EdgeListResponse)
async def list_edges(...) -> EdgeListResponse:
    ...


@router.get(
    "/edges/{edge_id}",
    tags=["edges"],
    operation_id="edges-get",
    response_model=EdgeDetail,
)
async def get_edge(...) -> EdgeDetail | JSONResponse:
    ...


@router.patch(
    "/edges/{edge_id}",
    tags=["edges"],
    operation_id="edges-curate",
    response_model=EdgeOut,
)
async def curate_edge(...) -> EdgeOut | JSONResponse:
    ...


@router.get(
    "/graph",
    tags=["graph"],
    operation_id="graph-subgraph",
    response_model=SubgraphResponse,
)
async def get_subgraph(...) -> SubgraphResponse:
    ...
```

### 4.3 SSE endpoint exclusion

`openapi-fetch` is excellent for request/response APIs, but it is not the right abstraction for the live SSE stream. Keep the endpoint in the backend, but remove it from the generated contract.

**Target file:** `apps/api/src/archlens/api/routes/scans.py`

```python
@router.get(
    "/{scan_id}/events",
    operation_id="scans-events",
    include_in_schema=False,
)
async def scan_events(
    scan_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),  # noqa: B008
    _user: str = Depends(get_current_user),  # noqa: B008
) -> StreamingResponse:
    scan = await scanning_svc.get_scan(scan_id, db)
    if scan is None:
        raise HTTPException(status_code=404, detail={"error": {"code": "SCAN_NOT_FOUND"}})
    return StreamingResponse(
        event_generator(scan_id, request),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
```

**Result**

- `/api/v1/scans/{scan_id}/events` remains callable.
- It does not appear in `packages/api-client/openapi.json`.
- Stream B continues to use its dedicated SSE client helper for this route.

### 4.4 Response model audit

**JSON endpoints**

- Keep `response_model=` on every JSON endpoint exactly as today.
- Add explicit `operation_id=` everywhere.
- Add `responses={...}` only where error or file metadata needs clarification; do not replace existing `response_model`.

**Streaming endpoints**

- `GET /api/v1/scans/{scan_id}/events` stays without `response_model` and is excluded from schema.
- `GET /api/v1/export/nodes`
- `GET /api/v1/export/edges`
- `GET /api/v1/export/graph`

Those three export routes should stay as `StreamingResponse`, but they should advertise binary payloads in OpenAPI so `openapi-typescript` still captures them:

```python
@router.get(
    "/export/nodes",
    tags=["export"],
    operation_id="export-nodes",
    responses={
        200: {
            "description": "Node export file",
            "content": {
                "application/json": {"schema": {"type": "string", "format": "binary"}},
                "text/csv": {"schema": {"type": "string", "format": "binary"}},
            },
            "headers": {
                "Content-Disposition": {
                    "description": "Attachment filename",
                    "schema": {"type": "string"},
                }
            },
        }
    },
)
async def export_nodes(
    format: str = Query(default="json", pattern="^(csv|json)$"),
    type: str | None = None,
    repo_id: str | None = None,
    db: AsyncSession = Depends(get_db),  # noqa: B008
    _user: str = Depends(get_current_user),  # noqa: B008
) -> StreamingResponse:
    ...
```

### 4.5 Schema export script

Commit the generated schema to the repo. Do **not** rely on ephemeral build artifacts; Stream C needs a committed baseline to detect drift.

**New file:** `apps/api/src/archlens/scripts/export_openapi.py`

```python
from __future__ import annotations

import json
from pathlib import Path

from archlens.main import create_app

ROOT = Path(__file__).resolve().parents[5]
OUTPUT = ROOT / "packages" / "api-client" / "openapi.json"


def main() -> None:
    app = create_app()
    schema = app.openapi()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(
        json.dumps(schema, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
```

**Root script wiring in `package.json`:**

```json
{
  "scripts": {
    "codegen:openapi": "cd apps/api && python -m archlens.scripts.export_openapi",
    "codegen:client": "pnpm codegen:openapi && pnpm --filter @archlens/api-client codegen",
    "codegen:check": "pnpm codegen:client && git diff --exit-code -- packages/api-client/openapi.json packages/api-client/src/schema.d.ts"
  }
}
```

## 5. Client Package Setup

### 5.1 Package dependencies

Use the current stable versions requested for this stream:

- `openapi-typescript`: `7.13.0`
- `openapi-fetch`: `0.12.5`

**Target file:** `packages/api-client/package.json`

```json
{
  "name": "@archlens/api-client",
  "version": "0.0.0",
  "private": true,
  "type": "module",
  "main": "./src/index.ts",
  "types": "./src/index.ts",
  "exports": {
    ".": "./src/index.ts",
    "./schema": "./src/schema.d.ts",
    "./openapi.json": "./openapi.json"
  },
  "files": ["openapi.json", "src"],
  "scripts": {
    "codegen": "openapi-typescript ./openapi.json -o ./src/schema.d.ts",
    "typecheck": "tsc -p tsconfig.json --noEmit"
  },
  "dependencies": {
    "openapi-fetch": "0.12.5"
  },
  "devDependencies": {
    "openapi-typescript": "7.13.0",
    "typescript": "6.0.2"
  }
}
```

### 5.2 Codegen script

The package-local script stays small and deterministic:

```json
{
  "scripts": {
    "codegen": "openapi-typescript ./openapi.json -o ./src/schema.d.ts"
  }
}
```

The intended execution flow is:

1. `pnpm codegen:openapi`
2. `pnpm --filter @archlens/api-client codegen`
3. `pnpm --filter @archlens/api-client typecheck`

### 5.3 Generated types structure

The generated file should be committed as `packages/api-client/src/schema.d.ts`. The important exports are `paths`, `operations`, and `components`.

```ts
export interface paths {
  "/api/v1/health/live": {
    get: operations["health-live"];
  };
  "/api/v1/scans/{scan_id}": {
    get: operations["scans-get"];
  };
  "/api/v1/export/graph": {
    get: operations["export-graph"];
  };
}

export interface operations {
  "health-live": {
    responses: {
      200: {
        content: {
          "application/json": components["schemas"]["HealthLiveResponse"];
        };
      };
    };
  };
  "scans-get": {
    parameters: {
      path: {
        scan_id: string;
      };
    };
    responses: {
      200: {
        content: {
          "application/json": components["schemas"]["ScanDetail"];
        };
      };
    };
  };
  "export-graph": {
    responses: {
      200: {
        content: {
          "application/json": string;
          "text/csv": string;
        };
      };
    };
  };
}

export interface components {
  schemas: {
    HealthLiveResponse: {
      status: string;
    };
    ScanDetail: {
      id: string;
      status: string;
      parameters: Record<string, unknown>;
      error_log: Record<string, unknown>[];
    };
  };
}
```

**Practical note**

- `openapi-fetch` uses `paths` for runtime calls.
- `operations` is still valuable for contract review, operation-ID drift detection, and type-level references in tests.

### 5.4 Client factory

**New file:** `packages/api-client/src/client.ts`

```ts
import createClient from "openapi-fetch";

import { createAuthMiddleware } from "./middleware";
import type { paths } from "./schema";

export interface ArchLensClientOptions {
  baseUrl: string;
  token?: string | null;
  fetch?: typeof globalThis.fetch;
}

export function createArchLensClient(options: ArchLensClientOptions) {
  const client = createClient<paths>({
    baseUrl: options.baseUrl.replace(/\/+$/, ""),
    fetch: options.fetch,
  });

  client.use(createAuthMiddleware(() => options.token));

  return client;
}

export type ArchLensClient = ReturnType<typeof createArchLensClient>;
```

**Usage target**

```ts
import { createArchLensClient } from "@archlens/api-client";

const client = createArchLensClient({
  baseUrl: import.meta.env.VITE_API_BASE_URL,
  token: localStorage.getItem("archlens.token"),
});

const { data, error } = await client.GET("/api/v1/scans", {
  params: { query: { page: 1, page_size: 25 } },
});
```

### 5.5 Auth middleware

**New file:** `packages/api-client/src/middleware.ts`

```ts
import type { Middleware } from "openapi-fetch";

export function createAuthMiddleware(
  getToken: () => string | null | undefined,
): Middleware {
  return {
    onRequest({ request }) {
      const token = getToken();
      if (!token) {
        return request;
      }

      request.headers.set("Authorization", `Bearer ${token}`);
      return request;
    },
  };
}
```

This keeps auth centralized and avoids every Stream B query/mutation manually setting headers.

### 5.6 Package exports

**Target file:** `packages/api-client/src/index.ts`

```ts
export { createArchLensClient } from "./client";
export type { ArchLensClient, ArchLensClientOptions } from "./client";
export { createAuthMiddleware } from "./middleware";
export type { components, operations, paths } from "./schema";
```

This gives Stream B one stable import surface:

- `createArchLensClient` for runtime access
- `paths` for low-level helper typing when needed
- `operations` and `components` for contract-aware utilities and tests

### 5.7 TypeScript configuration

**Target file:** `packages/api-client/tsconfig.json`

```json
{
  "extends": "../../tsconfig.base.json",
  "compilerOptions": {
    "baseUrl": ".",
    "outDir": "dist",
    "rootDir": "src",
    "module": "ESNext",
    "moduleResolution": "Bundler",
    "lib": ["ES2023", "DOM", "DOM.Iterable"],
    "noUncheckedIndexedAccess": true
  },
  "include": ["src"]
}
```

Key intent:

- include DOM libs because `fetch`, `Request`, and `Response` are first-class here
- enable `noUncheckedIndexedAccess` because it pairs well with generated schema types
- keep config local to the package rather than forcing a repo-wide TypeScript policy change in this stream

## 6. Operation ID Mapping

`openapi-fetch` does not generate operation-named runtime functions. In the table below, **Generated method name** means the canonical runtime call Stream B should use, while the matching generated type key is always `operations["<operationId>"]`.

| Method + path | Tag | operationId | Generated method name |
| --- | --- | --- | --- |
| `GET /api/v1/health/live` | `health` | `health-live` | `client.GET("/api/v1/health/live")` |
| `GET /api/v1/health/ready` | `health` | `health-ready` | `client.GET("/api/v1/health/ready")` |
| `POST /api/v1/auth/token` | `auth` | `auth-token` | `client.POST("/api/v1/auth/token")` |
| `GET /api/v1/auth/me` | `auth` | `auth-me` | `client.GET("/api/v1/auth/me")` |
| `GET /api/v1/settings/bitbucket` | `settings` | `settings-get-bitbucket` | `client.GET("/api/v1/settings/bitbucket")` |
| `PUT /api/v1/settings/bitbucket` | `settings` | `settings-update-bitbucket` | `client.PUT("/api/v1/settings/bitbucket")` |
| `POST /api/v1/settings/bitbucket/test` | `settings` | `settings-test-bitbucket` | `client.POST("/api/v1/settings/bitbucket/test")` |
| `GET /api/v1/bitbucket/projects` | `bitbucket` | `bitbucket-list-projects` | `client.GET("/api/v1/bitbucket/projects")` |
| `GET /api/v1/bitbucket/projects/{project_key}/repos` | `bitbucket` | `bitbucket-list-repos` | `client.GET("/api/v1/bitbucket/projects/{project_key}/repos")` |
| `POST /api/v1/scans` | `scans` | `scans-create` | `client.POST("/api/v1/scans")` |
| `GET /api/v1/scans` | `scans` | `scans-list` | `client.GET("/api/v1/scans")` |
| `GET /api/v1/scans/{scan_id}` | `scans` | `scans-get` | `client.GET("/api/v1/scans/{scan_id}")` |
| `GET /api/v1/scans/{scan_id}/repos` | `scans` | `scans-list-repos` | `client.GET("/api/v1/scans/{scan_id}/repos")` |
| `POST /api/v1/scans/{scan_id}/retry` | `scans` | `scans-retry` | `client.POST("/api/v1/scans/{scan_id}/retry")` |
| `GET /api/v1/scans/{scan_id}/events` | `scans` | `scans-events` | `Not generated — excluded from schema` |
| `GET /api/v1/nodes` | `nodes` | `nodes-list` | `client.GET("/api/v1/nodes")` |
| `GET /api/v1/nodes/{node_id}` | `nodes` | `nodes-get` | `client.GET("/api/v1/nodes/{node_id}")` |
| `GET /api/v1/nodes/{node_id}/neighbors` | `nodes` | `nodes-neighbors` | `client.GET("/api/v1/nodes/{node_id}/neighbors")` |
| `GET /api/v1/edges` | `edges` | `edges-list` | `client.GET("/api/v1/edges")` |
| `GET /api/v1/edges/{edge_id}` | `edges` | `edges-get` | `client.GET("/api/v1/edges/{edge_id}")` |
| `PATCH /api/v1/edges/{edge_id}` | `edges` | `edges-curate` | `client.PATCH("/api/v1/edges/{edge_id}")` |
| `GET /api/v1/graph` | `graph` | `graph-subgraph` | `client.GET("/api/v1/graph")` |
| `GET /api/v1/export/nodes` | `export` | `export-nodes` | `client.GET("/api/v1/export/nodes", { parseAs: "blob" })` |
| `GET /api/v1/export/edges` | `export` | `export-edges` | `client.GET("/api/v1/export/edges", { parseAs: "blob" })` |
| `GET /api/v1/export/graph` | `export` | `export-graph` | `client.GET("/api/v1/export/graph", { parseAs: "blob" })` |

## 7. Edge Cases & Gotchas

### 7.1 SSE streaming (not coverable by openapi-fetch)

- `GET /api/v1/scans/{scan_id}/events` should remain a manual integration.
- Keep `include_in_schema=False` so the generated client does not imply normal request/response semantics for an infinite stream.
- Stream B should continue using its existing fetch/`ReadableStream` SSE helper rather than trying to coerce this into `openapi-fetch`.

### 7.2 StreamingResponse for exports

- `StreamingResponse` is fine to keep in FastAPI.
- The important contract fix is the explicit `responses[200].content` block for both `application/json` and `text/csv`.
- Do not invent fake Pydantic response models for file downloads; use binary response schemas instead.

### 7.3 Comma-separated query params

- Several graph filters are currently plain strings representing comma-separated values (`edge_types`, `node_types`).
- Leave them as strings in Phase 3 Stream A so codegen matches the actual backend today.
- Stream B should send joined strings such as `"CALLS,USES_DB"` rather than arrays until the backend contract is intentionally changed.

### 7.4 Path params with special chars (node IDs with colons)

- Node IDs like `svc:orders-service` must be passed as raw path values, not pre-encoded.
- `openapi-fetch` path serialization should handle URL encoding during substitution.
- Add a schema smoke test that exercises `/api/v1/nodes/{node_id}` and `/api/v1/nodes/{node_id}/neighbors` typing with colon-bearing IDs.

### 7.5 File download responses

- For browser consumers, prefer `parseAs: "blob"` for all export routes.
- Read `response.headers.get("Content-Disposition")` to recover the filename when present.
- If a caller needs raw streaming semantics later, `openapi-fetch` also supports `parseAs: "stream"`, but that is not required for initial frontend adoption.

## 8. Test Plan

### 8.1 Schema validity test

Add `apps/api/tests/unit/test_openapi_schema.py` with assertions for:

- OpenAPI version starts with `3.1`
- every included operation ID is unique
- `/api/v1/scans/{scan_id}/events` is absent
- `/api/v1/export/nodes`, `/api/v1/export/edges`, and `/api/v1/export/graph` expose both `application/json` and `text/csv`
- committed `packages/api-client/openapi.json` matches the current `create_app().openapi()` export after regeneration

Recommended command:

```bash
pnpm api:test
```

### 8.2 Generated types compilation test

After exporting the schema and regenerating types, verify the package compiles:

```bash
pnpm codegen:client
pnpm --filter @archlens/api-client typecheck
```

This catches:

- broken imports in `src/index.ts`
- `openapi-fetch` typing incompatibilities
- malformed generated `schema.d.ts`

### 8.3 Client instantiation test

Add a tiny smoke test file in the package, or a type-only fixture consumed by `tsc`, that verifies client creation and one protected call shape:

```ts
import { createArchLensClient } from "./index";

const client = createArchLensClient({
  baseUrl: "http://localhost:8000",
  token: "test-token",
});

void client.GET("/api/v1/auth/me");
void client.GET("/api/v1/nodes/{node_id}", {
  params: {
    path: {
      node_id: "svc:orders-service",
    },
  },
});
```

The goal is not a network integration test; it is a compile-time proof that the generated package is consumable.

## 9. Integration Points

- **Stream B (frontend migration)** consumes `@archlens/api-client` and should replace handwritten wrappers incrementally:
  - migrate JSON request/response endpoints first
  - keep SSE on the manual helper
  - keep export/download UX on a thin helper that calls generated routes with `parseAs: "blob"`
- **Stream C (contract tests + CI drift)** should reuse the scripts established here:
  - `pnpm codegen:openapi`
  - `pnpm codegen:client`
  - `pnpm --filter @archlens/api-client typecheck`
  - `git diff --exit-code -- packages/api-client/openapi.json packages/api-client/src/schema.d.ts`
- **Backend follow-on work** should treat operation IDs and tag assignments as public contract surface; renaming them becomes a contract change, not an internal refactor.

## 10. Implementation Sequence

1. Update `apps/api/src/archlens/main.py` with `openapi_tags` and `generate_unique_id_function`.
2. Add explicit `operation_id=` values across all five route files.
3. Move `health.py` and `graph.py` to single-tag-per-route metadata.
4. Exclude `GET /api/v1/scans/{scan_id}/events` from schema with `include_in_schema=False`.
5. Add explicit binary response metadata for the three export endpoints.
6. Create `apps/api/src/archlens/scripts/export_openapi.py` and root `codegen:openapi` / `codegen:client` scripts.
7. Generate and commit `packages/api-client/openapi.json`.
8. Populate `packages/api-client` with dependencies, `schema.d.ts`, `client.ts`, `middleware.ts`, and `index.ts`.
9. Add backend schema tests plus package typecheck smoke coverage.
10. Hand off the generated package and stable contract naming to Stream B and Stream C.
