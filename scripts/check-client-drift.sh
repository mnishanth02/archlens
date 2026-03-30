#!/usr/bin/env bash
# Detect drift between committed schema.d.ts and current openapi.json.
# Exit 1 if they differ, meaning someone updated openapi.json without
# regenerating the TypeScript types.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

echo "==> Regenerating TypeScript types..."
cd "$ROOT_DIR"
pnpm --filter @archlens/api-client generate

echo "==> Checking for drift..."
if git diff --exit-code packages/api-client/src/schema.d.ts; then
    echo "✅ schema.d.ts is up to date"
else
    echo "❌ schema.d.ts is stale! Run 'pnpm api-client:generate' and commit the result."
    exit 1
fi
