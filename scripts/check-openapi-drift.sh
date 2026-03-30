#!/usr/bin/env bash
# Detect drift between committed openapi.json and current backend schema.
# Exit 1 if they differ, meaning someone changed backend routes without
# regenerating the client.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

echo "==> Exporting current OpenAPI schema..."
cd "$ROOT_DIR/apps/api"
python "$ROOT_DIR/scripts/export-openapi.py"

echo "==> Checking for drift..."
cd "$ROOT_DIR"
if git diff --exit-code packages/api-client/openapi.json; then
    echo "✅ openapi.json is up to date"
else
    echo "❌ openapi.json is stale! Run 'python scripts/export-openapi.py' and commit the result."
    exit 1
fi
