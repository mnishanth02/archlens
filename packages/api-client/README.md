# @archlens/api-client

Auto-generated TypeScript client for the ArchLens API.

## Status

**Phase 0**: Empty scaffold. This package exists to satisfy the pnpm workspace
configuration and allow `apps/web` to declare a workspace dependency in Phase 3.

**Phase 3**: This package will be populated by `openapi-typescript` + `openapi-fetch`
code generation from the FastAPI OpenAPI schema.

## Usage (Phase 3+)

```ts
import { client } from "@archlens/api-client";

const response = await client.GET("/api/v1/health/live");
```
