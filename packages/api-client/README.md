# @archlens/api-client

Auto-generated TypeScript client for the ArchLens API.

## Status

This package is generated from the FastAPI OpenAPI schema and provides:

- `openapi.json` — exported API contract
- `src/schema.d.ts` — generated TypeScript types from `openapi-typescript`
- `src/client.ts` — typed `openapi-fetch` client factory

## Usage (Phase 3+)

```ts
import { createApiClient } from "@archlens/api-client";

const client = createApiClient({ baseUrl: "/api/v1" });
const response = await client.GET("/health/live");
```
 
## Regenerating

```bash
pnpm api-client:generate
```
