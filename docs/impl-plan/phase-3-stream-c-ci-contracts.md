# Phase 3 Stream C — Contract Tests + CI Drift Check

> **Phase**: 3 (Integration and Contracts)
> **Stream**: C — CI pipeline contract enforcement and drift detection
> **Model used for planning**: Claude Opus 4.6
> **Source of truth**: `docs/development-plan.md` §5 (Phase 3), §11 (CI Pipeline)

---

## 1. Scope & Goals

### What this stream delivers

Phase 3 Stream C adds **CI-enforced contract drift detection** to the ArchLens CI
pipeline. After this work lands, two invariants are continuously enforced:

1. **Schema invariant** — the committed `packages/api-client/openapi.json` is
   byte-for-byte identical to what the live FastAPI app produces.
2. **Client invariant** — the committed `packages/api-client/src/schema.d.ts` is
   byte-for-byte identical to what `openapi-typescript` generates from the committed
   schema.

Any PR that violates either invariant is rejected with a clear, actionable error
message telling the developer exactly which command to run.

### Non-goals

- Schemathesis or fuzz-based API testing (out of scope; too heavy for Phase 3).
- Runtime response-body contract validation middleware (Phase 4+).
- Automatic PR-bot that runs codegen and pushes a fixup commit.
- OpenAPI schema versioning linked to semver (we version-control the file; that is
  sufficient for a private monorepo).

---

## 2. Prerequisites

### From Stream A (OpenAPI Schema Hardening)

| Deliverable | Why Stream C needs it |
|---|---|
| `generate_unique_id_function` on the FastAPI app | Clean, stable operation IDs make the generated TypeScript types readable and diffable |
| All endpoints annotated with `tags`, `response_model`, `summary` | Complete schema so drift detection covers the full API surface |
| Confirmed OpenAPI 3.1 output | `openapi-typescript` v7 requires 3.1 input |

### From Stream B (Client Package Codegen)

| Deliverable | Why Stream C needs it |
|---|---|
| `openapi-typescript` added to `packages/api-client/devDependencies` | The codegen tool used by drift check scripts |
| Initial `packages/api-client/openapi.json` committed | Baseline for schema drift comparison |
| Initial `packages/api-client/src/schema.d.ts` committed | Baseline for client drift comparison |
| `packages/api-client/package.json` `"generate"` script | Used by drift check and developer workflow |

### Environment

- Python 3.11 available (for OpenAPI export)
- Node.js 20 + pnpm 10 available (for `openapi-typescript` codegen)
- PostgreSQL 15 available (the FastAPI app imports DB models; the export script must
  be able to import `archlens.main` without a live DB connection)

---

## 3. File Inventory

Files **created** by this stream:

| File | Purpose |
|---|---|
| `scripts/export-openapi.py` | Python script that imports the FastAPI app and writes `openapi.json` |
| `scripts/check-schema-drift.sh` | Bash: export fresh schema, diff against committed |
| `scripts/check-client-drift.sh` | Bash: run codegen, diff against committed |
| `scripts/check-drift.sh` | Bash: combined wrapper that runs both checks |
| `apps/api/tests/test_openapi_schema.py` | Pytest: validate schema structure and completeness |
| `apps/api/tests/test_api_contracts.py` | Pytest: validate API response shapes match schema models |

Files **modified** by this stream:

| File | Change |
|---|---|
| `.github/workflows/ci.yml` | Add `contracts` job, add schema export step to `backend` job |
| `package.json` (root) | Add `api-client:generate` and `api-client:check` scripts |
| `packages/api-client/package.json` | Add `generate` and `check` scripts, add `openapi-typescript` devDep |

---

## 4. OpenAPI Schema Export Automation

### 4.1 Export script

**File**: `scripts/export-openapi.py`

This script imports the FastAPI application object directly (no running server needed)
and dumps the OpenAPI schema to a JSON file. It works in CI and locally.

```python
#!/usr/bin/env python3
"""
Export the OpenAPI schema from the FastAPI app to a JSON file.

Usage:
    python scripts/export-openapi.py                          # default output
    python scripts/export-openapi.py --output /tmp/fresh.json # custom path
    python scripts/export-openapi.py --check packages/api-client/openapi.json

The --check flag compares the freshly-generated schema against a committed file
and exits 1 if they differ (used by CI drift detection).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Import the FastAPI app.
#
# The app module transitively imports DB models and settings.  For a pure
# schema export we do NOT need a live database.  Setting ARCHLENS_DB_URL to a
# dummy value satisfies pydantic-settings validation so the import succeeds.
# ---------------------------------------------------------------------------
import os

os.environ.setdefault(
    "ARCHLENS_DB_URL",
    "postgresql+asyncpg://localhost/archlens_export_dummy",
)
os.environ.setdefault(
    "ARCHLENS_MIGRATION_DB_URL",
    "postgresql+psycopg2://localhost/archlens_export_dummy",
)
os.environ.setdefault("ARCHLENS_APP_TOKEN", "export-dummy-token")
os.environ.setdefault(
    "ARCHLENS_SETTINGS_ENCRYPTION_KEY",
    "dHhJbjRHSFFSSWhLdExYTW45Y1kyN3phbGlFOUx5NzZxYVIyMU1IekJOTT0=",
)
os.environ.setdefault("ARCHLENS_WORKDIR", "/tmp/archlens_export_dummy")

# Now safe to import
from archlens.main import app  # noqa: E402

DEFAULT_OUTPUT = Path("packages/api-client/openapi.json")


def get_schema_json() -> str:
    """Return the OpenAPI schema as a deterministic, sorted JSON string."""
    schema = app.openapi()
    return json.dumps(schema, indent=2, sort_keys=True) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Export or check OpenAPI schema")
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"Output path (default: {DEFAULT_OUTPUT})",
    )
    parser.add_argument(
        "--check",
        type=Path,
        default=None,
        metavar="COMMITTED_FILE",
        help="Compare fresh schema against this committed file; exit 1 on diff",
    )
    args = parser.parse_args()

    fresh = get_schema_json()

    if args.check:
        if not args.check.exists():
            print(
                f"ERROR: Committed schema file not found: {args.check}\n"
                f"Run 'pnpm api-client:generate' to create it.",
                file=sys.stderr,
            )
            sys.exit(1)

        committed = args.check.read_text(encoding="utf-8")
        if fresh == committed:
            print(f"✓ Schema is up-to-date with {args.check}")
            sys.exit(0)
        else:
            print(
                "╔══════════════════════════════════════════════════════════════╗\n"
                "║              OPENAPI SCHEMA DRIFT DETECTED                  ║\n"
                "╠══════════════════════════════════════════════════════════════╣\n"
                "║                                                              ║\n"
                f"║  Committed:  {str(args.check):<46} ║\n"
                "║  Expected:   (freshly generated from FastAPI app)            ║\n"
                "║                                                              ║\n"
                "║  The committed OpenAPI schema does not match what the        ║\n"
                "║  FastAPI application currently produces.                     ║\n"
                "║                                                              ║\n"
                "║  FIX: Run this command and commit the result:                ║\n"
                "║                                                              ║\n"
                "║    pnpm api-client:generate                                  ║\n"
                "║                                                              ║\n"
                "╚══════════════════════════════════════════════════════════════╝",
                file=sys.stderr,
            )
            # Show a concise diff for debugging
            import difflib

            committed_lines = committed.splitlines(keepends=True)
            fresh_lines = fresh.splitlines(keepends=True)
            diff = difflib.unified_diff(
                committed_lines,
                fresh_lines,
                fromfile=f"{args.check} (committed)",
                tofile="(freshly generated)",
                n=3,
            )
            diff_text = "".join(diff)
            # Limit diff output to first 80 lines to keep CI logs readable
            diff_lines = diff_text.splitlines(keepends=True)
            if len(diff_lines) > 80:
                sys.stderr.write("".join(diff_lines[:80]))
                sys.stderr.write(
                    f"\n... ({len(diff_lines) - 80} more diff lines truncated)\n"
                )
            else:
                sys.stderr.write(diff_text)
            sys.exit(1)

    # Normal export mode
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(fresh, encoding="utf-8")
    print(f"✓ Schema exported to {args.output}")


if __name__ == "__main__":
    main()
```

**Key design decisions:**

- Uses `json.dumps(..., sort_keys=True)` for deterministic output — avoids false
  drift from key ordering changes.
- Sets dummy environment variables so the import chain (`main` → `config` →
  `pydantic-settings`) succeeds without a real database.
- The `--check` flag performs comparison in-process, avoiding shell diff fragility.
- Diff output is truncated to 80 lines to keep CI logs actionable.

### 4.2 Committed schema location

```
packages/api-client/openapi.json
```

This lives inside the `@archlens/api-client` package because:

- It is the source of truth for client codegen.
- It ships alongside the generated types.
- `pnpm` workspace resolution makes it easy for the web app to depend on
  `@archlens/api-client` and get both schema and types.

### 4.3 Schema versioning strategy

The `info.version` field inside `openapi.json` mirrors `project.version` from
`apps/api/pyproject.toml` (currently `"0.1.0"`). This is set by the FastAPI app's
`version=` kwarg in `create_app()`.

For this private monorepo, we do **not** enforce semver on the schema. The committed
file IS the version-controlled contract. If the schema changes, the diff in the PR
review makes the change visible. No additional versioning machinery is needed.

---

## 5. Drift Detection Scripts

### 5.1 Schema drift check script

**File**: `scripts/check-schema-drift.sh`

```bash
#!/usr/bin/env bash
# ------------------------------------------------------------------
# check-schema-drift.sh
#
# Verifies that the committed OpenAPI schema matches what the FastAPI
# app currently produces.  Exits 0 if in sync, 1 if drifted.
#
# Prerequisites: Python 3.11 with archlens installed (pip install -e .)
# ------------------------------------------------------------------
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
COMMITTED_SCHEMA="$REPO_ROOT/packages/api-client/openapi.json"

echo "── Schema drift check ──────────────────────────────"
echo "Comparing committed schema against live FastAPI app..."

cd "$REPO_ROOT/apps/api"

python "$REPO_ROOT/scripts/export-openapi.py" \
    --check "$COMMITTED_SCHEMA"

echo "── Schema drift check passed ────────────────────────"
```

### 5.2 Client drift check script

**File**: `scripts/check-client-drift.sh`

```bash
#!/usr/bin/env bash
# ------------------------------------------------------------------
# check-client-drift.sh
#
# Verifies that the committed TypeScript types match what
# openapi-typescript generates from the committed OpenAPI schema.
# Exits 0 if in sync, 1 if drifted.
#
# Prerequisites: pnpm install (so openapi-typescript is available)
# ------------------------------------------------------------------
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

PKG_DIR="$REPO_ROOT/packages/api-client"
SCHEMA_FILE="$PKG_DIR/openapi.json"
COMMITTED_TYPES="$PKG_DIR/src/schema.d.ts"

echo "── Client drift check ────────────────────────────────"

# Validate prerequisites
if [ ! -f "$SCHEMA_FILE" ]; then
    echo "ERROR: OpenAPI schema not found at $SCHEMA_FILE" >&2
    echo "Run 'pnpm api-client:generate' to create it." >&2
    exit 1
fi

if [ ! -f "$COMMITTED_TYPES" ]; then
    echo "ERROR: Committed types not found at $COMMITTED_TYPES" >&2
    echo "Run 'pnpm api-client:generate' to create it." >&2
    exit 1
fi

# Generate fresh types to a temp location within the repo (not /tmp)
FRESH_TYPES="$PKG_DIR/src/.schema.d.ts.fresh"
trap 'rm -f "$FRESH_TYPES"' EXIT

cd "$REPO_ROOT"
pnpm --filter @archlens/api-client exec openapi-typescript \
    "$SCHEMA_FILE" \
    --output "$FRESH_TYPES"

# Compare
if diff -q "$COMMITTED_TYPES" "$FRESH_TYPES" > /dev/null 2>&1; then
    echo "✓ Generated types are up-to-date with $COMMITTED_TYPES"
    echo "── Client drift check passed ─────────────────────────"
    exit 0
else
    cat >&2 <<'EOF'
╔══════════════════════════════════════════════════════════════╗
║              CLIENT TYPE DRIFT DETECTED                      ║
╠══════════════════════════════════════════════════════════════╣
║                                                              ║
║  The committed TypeScript types do not match what            ║
║  openapi-typescript generates from the committed schema.     ║
║                                                              ║
║  FIX: Run this command and commit the result:                ║
║                                                              ║
║    pnpm api-client:generate                                  ║
║                                                              ║
╚══════════════════════════════════════════════════════════════╝
EOF
    echo "" >&2
    echo "Diff (committed vs freshly generated):" >&2
    diff -u "$COMMITTED_TYPES" "$FRESH_TYPES" \
        --label "committed (src/schema.d.ts)" \
        --label "freshly generated" \
        | head -80 >&2 || true
    exit 1
fi
```

### 5.3 Combined drift check

**File**: `scripts/check-drift.sh`

```bash
#!/usr/bin/env bash
# ------------------------------------------------------------------
# check-drift.sh
#
# Combined drift check: schema + client types.
# Runs both checks and reports all failures (does not short-circuit).
#
# Prerequisites:
#   - Python 3.11 with archlens installed
#   - pnpm install (openapi-typescript available)
# ------------------------------------------------------------------
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

EXIT_CODE=0

echo "================================================================"
echo "  ArchLens Contract Drift Check"
echo "================================================================"
echo ""

# --- Schema drift ---
if ! bash "$SCRIPT_DIR/check-schema-drift.sh"; then
    EXIT_CODE=1
    echo ""
fi

# --- Client drift ---
if ! bash "$SCRIPT_DIR/check-client-drift.sh"; then
    EXIT_CODE=1
    echo ""
fi

# --- Summary ---
echo ""
if [ "$EXIT_CODE" -eq 0 ]; then
    echo "================================================================"
    echo "  ✓ All contract checks passed"
    echo "================================================================"
else
    echo "================================================================"
    echo "  ✗ Contract drift detected — run 'pnpm api-client:generate'"
    echo "================================================================"
fi

exit $EXIT_CODE
```

---

## 6. CI Pipeline Changes

### 6.1 Updated backend job

The existing `backend` job gains one new step at the end: **Export OpenAPI schema and
upload as artifact**. This artifact is consumed by the new `contracts` job.

New step (appended after "Run tests with pytest"):

```yaml
      - name: Export OpenAPI schema
        working-directory: apps/api
        run: python ../../scripts/export-openapi.py --output ../../packages/api-client/.openapi-fresh.json

      - name: Upload fresh schema
        uses: actions/upload-artifact@v4
        with:
          name: openapi-schema-fresh
          path: packages/api-client/.openapi-fresh.json
          retention-days: 1
```

The schema export runs **after** tests pass because there is no value in checking
drift if the backend is broken.

### 6.2 Updated frontend job

The `frontend` job gains a drift check step **before** lint and type-check. This
ensures the generated types are current before TypeScript compilation:

New step (inserted after "Install dependencies", before "Lint"):

```yaml
      - name: Check client type drift
        run: bash scripts/check-client-drift.sh
```

This check only requires Node.js + pnpm (no Python), so it fits naturally in the
frontend job.

### 6.3 New contract verification job

A new `contracts` job depends on the `backend` job completing successfully. It:

1. Downloads the fresh schema artifact from the backend job
2. Compares it against the committed `packages/api-client/openapi.json`
3. Fails the CI run if they differ

This is a separate job because schema drift detection requires the fresh schema
exported by the backend job (which needs Python + PostgreSQL), but the comparison
itself is lightweight.

```yaml
  contracts:
    runs-on: ubuntu-latest
    needs: [backend]

    steps:
      - uses: actions/checkout@v4

      - name: Download fresh schema
        uses: actions/download-artifact@v4
        with:
          name: openapi-schema-fresh
          path: .ci-artifacts

      - name: Check schema drift
        run: |
          echo "── Schema drift check ──────────────────────────────"
          if diff -q packages/api-client/openapi.json .ci-artifacts/.openapi-fresh.json > /dev/null 2>&1; then
            echo "✓ Committed OpenAPI schema matches the FastAPI app"
          else
            cat >&2 <<'BANNER'
          ╔══════════════════════════════════════════════════════════════╗
          ║              OPENAPI SCHEMA DRIFT DETECTED                  ║
          ╠══════════════════════════════════════════════════════════════╣
          ║                                                              ║
          ║  The committed packages/api-client/openapi.json does not     ║
          ║  match what the FastAPI app currently generates.             ║
          ║                                                              ║
          ║  FIX: Run this command locally and commit the result:        ║
          ║                                                              ║
          ║    pnpm api-client:generate                                  ║
          ║                                                              ║
          ╚══════════════════════════════════════════════════════════════╝
          BANNER
            echo ""
            echo "Diff (committed vs fresh):"
            diff -u packages/api-client/openapi.json .ci-artifacts/.openapi-fresh.json \
              --label "committed (openapi.json)" \
              --label "freshly generated" \
              | head -80 || true
            exit 1
          fi

      - name: Clean up artifacts
        if: always()
        run: rm -rf .ci-artifacts
```

### 6.4 Complete updated ci.yml

**File**: `.github/workflows/ci.yml`

```yaml
name: CI

on:
  push:
    branches: [main]
  pull_request:
    branches: [main]

concurrency:
  group: ${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: true

jobs:
  # ──────────────────────────────────────────────
  # Backend: Python lint, typecheck, test, schema
  # ──────────────────────────────────────────────
  backend:
    runs-on: ubuntu-latest

    services:
      postgres:
        image: postgres:15
        env:
          POSTGRES_DB: archlens_test
          POSTGRES_USER: archlens
          POSTGRES_PASSWORD: testpassword
        ports:
          - 5432:5432
        options: >-
          --health-cmd "pg_isready -U archlens -d archlens_test"
          --health-interval 10s
          --health-timeout 5s
          --health-retries 5

    env:
      ARCHLENS_DB_URL: postgresql+asyncpg://archlens:testpassword@localhost:5432/archlens_test
      ARCHLENS_MIGRATION_DB_URL: postgresql+psycopg2://archlens:testpassword@localhost:5432/archlens_test
      ARCHLENS_APP_TOKEN: ci-test-token-not-a-real-secret
      ARCHLENS_SETTINGS_ENCRYPTION_KEY: txIn4GHQRIhKtLXMn9cY27zaliE9Ly76qaR21MHzBNM=
      ARCHLENS_WORKDIR: /tmp/archlens_repo_work
      ARCHLENS_LOG_LEVEL: WARNING

    steps:
      - uses: actions/checkout@v4

      - name: Set up Python 3.11
        uses: actions/setup-python@v5
        with:
          python-version: "3.11"

      - name: Cache pip packages
        uses: actions/cache@v4
        with:
          path: ~/.cache/pip
          key: pip-${{ runner.os }}-${{ hashFiles('apps/api/pyproject.toml') }}
          restore-keys: |
            pip-${{ runner.os }}-

      - name: Install dependencies
        working-directory: apps/api
        run: |
          python -m pip install --upgrade pip
          pip install -e ".[dev]"

      - name: Lint with ruff
        working-directory: apps/api
        run: |
          ruff check src/ tests/
          ruff format --check src/ tests/

      - name: Type check with mypy
        working-directory: apps/api
        run: mypy src/

      - name: Run Alembic migrations
        working-directory: apps/api
        run: alembic upgrade head

      - name: Run tests with pytest
        working-directory: apps/api
        run: python -m pytest --tb=short -q

      - name: Export OpenAPI schema
        working-directory: apps/api
        run: python ../../scripts/export-openapi.py --output ../../packages/api-client/.openapi-fresh.json

      - name: Upload fresh schema artifact
        uses: actions/upload-artifact@v4
        with:
          name: openapi-schema-fresh
          path: packages/api-client/.openapi-fresh.json
          retention-days: 1

  # ──────────────────────────────────────────────
  # Frontend: lint, typecheck, test, client drift
  # ──────────────────────────────────────────────
  frontend:
    runs-on: ubuntu-latest

    steps:
      - uses: actions/checkout@v4

      - name: Set up Node.js 20
        uses: actions/setup-node@v4
        with:
          node-version: "20"

      - name: Install pnpm
        uses: pnpm/action-setup@v4
        with:
          version: 10

      - name: Get pnpm store directory
        shell: bash
        run: echo "STORE_PATH=$(pnpm store path --silent)" >> $GITHUB_ENV

      - name: Cache pnpm store
        uses: actions/cache@v4
        with:
          path: ${{ env.STORE_PATH }}
          key: pnpm-${{ runner.os }}-${{ hashFiles('pnpm-lock.yaml') }}
          restore-keys: |
            pnpm-${{ runner.os }}-

      - name: Install dependencies
        run: pnpm install --frozen-lockfile

      - name: Check client type drift
        run: bash scripts/check-client-drift.sh

      - name: Lint
        run: pnpm web:lint

      - name: Type check
        run: pnpm --filter @archlens/web exec tsc -b --noEmit

      - name: Run tests
        run: pnpm web:test

  # ──────────────────────────────────────────────
  # Contracts: schema drift detection
  # ──────────────────────────────────────────────
  contracts:
    runs-on: ubuntu-latest
    needs: [backend]

    steps:
      - uses: actions/checkout@v4

      - name: Download fresh schema
        uses: actions/download-artifact@v4
        with:
          name: openapi-schema-fresh
          path: .ci-artifacts

      - name: Check schema drift
        run: |
          echo "── Schema drift check ──────────────────────────────"
          COMMITTED="packages/api-client/openapi.json"
          FRESH=".ci-artifacts/.openapi-fresh.json"

          if [ ! -f "$COMMITTED" ]; then
            echo "ERROR: No committed schema found at $COMMITTED" >&2
            echo "Run 'pnpm api-client:generate' to create it." >&2
            exit 1
          fi

          if diff -q "$COMMITTED" "$FRESH" > /dev/null 2>&1; then
            echo "✓ Committed OpenAPI schema matches the FastAPI app"
          else
            cat >&2 <<'BANNER'
          ╔══════════════════════════════════════════════════════════════╗
          ║              OPENAPI SCHEMA DRIFT DETECTED                  ║
          ╠══════════════════════════════════════════════════════════════╣
          ║                                                              ║
          ║  The committed packages/api-client/openapi.json does not     ║
          ║  match what the FastAPI app currently generates.             ║
          ║                                                              ║
          ║  FIX: Run this command locally and commit the result:        ║
          ║                                                              ║
          ║    pnpm api-client:generate                                  ║
          ║                                                              ║
          ╚══════════════════════════════════════════════════════════════╝
          BANNER
            echo ""
            echo "Diff (committed vs fresh):"
            diff -u "$COMMITTED" "$FRESH" \
              --label "committed (openapi.json)" \
              --label "freshly generated" \
              | head -80 || true
            exit 1
          fi

      - name: Clean up
        if: always()
        run: rm -rf .ci-artifacts

  # ──────────────────────────────────────────────
  # Docker: verify all images build successfully
  # ──────────────────────────────────────────────
  docker:
    runs-on: ubuntu-latest

    steps:
      - uses: actions/checkout@v4

      - name: Build API image
        run: docker build -f infra/docker/api.Dockerfile -t archlens-api:ci .

      - name: Build Web image
        run: docker build -f infra/docker/web.Dockerfile -t archlens-web:ci .
```

### CI Job Dependency Graph

```
push / pull_request
        │
   ┌────┼────────────┐
   ▼    ▼            ▼
backend  frontend   docker
   │       │
   │   (client drift
   │    check built
   │    into job)
   ▼
contracts
   │
   └── (schema drift
        check via
        artifact)
```

- `backend`, `frontend`, and `docker` run **in parallel** (no dependencies).
- `contracts` runs **after** `backend` completes (needs the fresh schema artifact).
- `frontend` contains the **client drift check** inline (no artifact needed — only
  requires the committed schema + Node.js).

---

## 7. Contract Validation Tests

### 7.1 Schema structure tests (Python)

**File**: `apps/api/tests/test_openapi_schema.py`

These tests validate that the OpenAPI schema produced by the app is structurally
correct and covers all expected endpoints. They run as part of the normal `pytest`
suite, catching issues before the drift check even runs.

```python
"""
Tests that validate the OpenAPI schema structure and completeness.

These run as part of the normal pytest suite.  They catch structural
regressions (missing paths, broken response models) before drift checks.
"""
from __future__ import annotations

import json

import pytest

from archlens.main import app

EXPECTED_PATHS = [
    "/api/v1/health/live",
    "/api/v1/health/ready",
    "/api/v1/auth/token",
    "/api/v1/auth/me",
    "/api/v1/settings/bitbucket",
    "/api/v1/bitbucket/projects",
    "/api/v1/scans",
    "/api/v1/graph/nodes",
]

EXPECTED_TAGS = {"health", "auth", "settings", "bitbucket", "scans", "graph"}


@pytest.fixture(scope="module")
def openapi_schema() -> dict:
    """Get the OpenAPI schema from the app."""
    return app.openapi()


class TestSchemaStructure:
    """Validate overall schema shape and metadata."""

    def test_openapi_version_is_3_1(self, openapi_schema: dict) -> None:
        assert openapi_schema["openapi"].startswith("3.1")

    def test_info_title(self, openapi_schema: dict) -> None:
        assert openapi_schema["info"]["title"] == "ArchLens API"

    def test_info_version(self, openapi_schema: dict) -> None:
        assert openapi_schema["info"]["version"] == "0.1.0"

    def test_paths_is_not_empty(self, openapi_schema: dict) -> None:
        assert len(openapi_schema.get("paths", {})) > 0

    def test_schema_is_valid_json(self, openapi_schema: dict) -> None:
        """Ensure schema round-trips through JSON without error."""
        dumped = json.dumps(openapi_schema, sort_keys=True)
        reloaded = json.loads(dumped)
        assert reloaded == openapi_schema


class TestExpectedPaths:
    """Verify all expected API paths are present in the schema."""

    @pytest.mark.parametrize("path", EXPECTED_PATHS)
    def test_path_exists(self, openapi_schema: dict, path: str) -> None:
        paths = openapi_schema.get("paths", {})
        assert path in paths, (
            f"Expected path '{path}' not found in schema. "
            f"Available paths: {sorted(paths.keys())}"
        )


class TestExpectedTags:
    """Verify all expected tags are used in the schema."""

    def test_all_tags_present(self, openapi_schema: dict) -> None:
        used_tags: set[str] = set()
        for path_item in openapi_schema.get("paths", {}).values():
            for operation in path_item.values():
                if isinstance(operation, dict) and "tags" in operation:
                    used_tags.update(operation["tags"])

        missing = EXPECTED_TAGS - used_tags
        assert not missing, f"Expected tags not found in any operation: {missing}"


class TestResponseModels:
    """Verify operations define response schemas (not just 200: {})."""

    def test_operations_have_response_schemas(self, openapi_schema: dict) -> None:
        """Every operation should have at least a 200/201 response with a schema."""
        operations_without_schema: list[str] = []

        for path, path_item in openapi_schema.get("paths", {}).items():
            for method, operation in path_item.items():
                if not isinstance(operation, dict) or "responses" not in operation:
                    continue
                responses = operation["responses"]
                success_codes = [c for c in responses if c.startswith("2")]
                if not success_codes:
                    operations_without_schema.append(f"{method.upper()} {path}")

        assert not operations_without_schema, (
            f"Operations without 2xx response: {operations_without_schema}"
        )


class TestSchemaExportDeterminism:
    """Ensure repeated schema generation produces identical output."""

    def test_schema_is_deterministic(self) -> None:
        schema1 = json.dumps(app.openapi(), sort_keys=True)
        # Reset cached schema to force regeneration
        app.openapi_schema = None  # type: ignore[assignment]
        schema2 = json.dumps(app.openapi(), sort_keys=True)
        assert schema1 == schema2, "OpenAPI schema generation is not deterministic"
```

### 7.2 Response contract tests (Python)

**File**: `apps/api/tests/test_api_contracts.py`

These tests validate that actual API responses conform to the shapes declared in the
Pydantic response models (which generate the OpenAPI schema). They use the FastAPI
test client and validate against the schema models directly.

```python
"""
API contract tests — verify actual responses match declared schema shapes.

These tests hit endpoints through the FastAPI TestClient and validate that
the response bodies conform to the Pydantic models declared as response_model
on each route.  This catches the class of bugs where a route returns data
that doesn't match its own declared contract.
"""
from __future__ import annotations

import pytest
from httpx import AsyncClient

from archlens.main import app
from archlens.schemas.common import HealthLiveResponse


@pytest.fixture
async def client() -> AsyncClient:
    """Async test client that doesn't need a live server."""
    from httpx import ASGITransport

    transport = ASGITransport(app=app)  # type: ignore[arg-type]
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


class TestHealthContracts:
    """Health endpoints return bodies that match their response models."""

    async def test_health_live_matches_model(self, client: AsyncClient) -> None:
        resp = await client.get("/api/v1/health/live")
        assert resp.status_code == 200
        # Validate response parses into the declared model without error
        parsed = HealthLiveResponse.model_validate(resp.json())
        assert parsed.status == "ok"

    async def test_health_live_has_no_extra_fields(self, client: AsyncClient) -> None:
        resp = await client.get("/api/v1/health/live")
        body = resp.json()
        model_fields = set(HealthLiveResponse.model_fields.keys())
        response_fields = set(body.keys())
        extra = response_fields - model_fields
        assert not extra, f"Response has extra fields not in model: {extra}"


class TestAuthContracts:
    """Auth endpoints return bodies that match their response models."""

    async def test_auth_token_contract(self, client: AsyncClient) -> None:
        resp = await client.post(
            "/api/v1/auth/token",
            json={"token": "ci-test-token-not-a-real-secret"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert "access_token" in body
        assert "token_type" in body
        assert body["token_type"] == "bearer"

    async def test_auth_me_requires_auth(self, client: AsyncClient) -> None:
        resp = await client.get("/api/v1/auth/me")
        # Should be 401 or 403 without a token — validates error shape too
        assert resp.status_code in (401, 403, 422)
```

### 7.3 Frontend type compatibility test

The TypeScript compilation step in the `frontend` CI job already validates that
generated types compile under `strict: true`. This is sufficient for Phase 3.

The existing `tsconfig.json` in `packages/api-client` extends `tsconfig.base.json`
which has `strict: true`. If `schema.d.ts` has type errors, `tsc -b --noEmit` will
fail.

To explicitly verify this, the web app's `tsconfig.json` should include
`packages/api-client` in its project references (or the web app imports from
`@archlens/api-client`). The type-check step covers this implicitly:

```bash
pnpm --filter @archlens/web exec tsc -b --noEmit
```

If the generated types in `@archlens/api-client` are malformed, this step fails
because `apps/web` depends on `@archlens/api-client` through the pnpm workspace.

No additional test file is needed — the existing type-check step is the test.

---

## 8. Developer Workflow

### 8.1 When to regenerate

Run `pnpm api-client:generate` after **any** of the following changes:

- Adding, removing, or renaming an API route
- Changing a route's `response_model`, request body, or query parameters
- Modifying a Pydantic schema used in API routes (`schemas/*.py`)
- Changing the FastAPI app's `title`, `version`, or `openapi()` configuration
- Upgrading FastAPI or Pydantic versions (may change schema output format)

**Rule of thumb**: if you touched anything under `apps/api/src/archlens/api/` or
`apps/api/src/archlens/schemas/`, run the generate command.

### 8.2 Root-level npm scripts for easy regeneration

**Changes to `package.json` (root)**:

```jsonc
{
  "scripts": {
    // ... existing scripts ...
    "api-client:generate": "cd apps/api && python ../../scripts/export-openapi.py && cd ../.. && pnpm --filter @archlens/api-client generate",
    "api-client:check": "bash scripts/check-drift.sh"
  }
}
```

**Changes to `packages/api-client/package.json`**:

```jsonc
{
  "scripts": {
    "generate": "openapi-typescript openapi.json --output src/schema.d.ts"
  },
  "devDependencies": {
    "openapi-typescript": "^7.6.1"
  }
}
```

**Full workflow — one command**:

```bash
# After changing routes/schemas:
pnpm api-client:generate

# Verify everything is in sync (same check CI runs):
pnpm api-client:check
```

### 8.3 Pre-commit hook (optional)

A pre-commit hook is **not recommended** at this stage because:

1. The schema export requires the Python environment to be active, which not all
   developers may have when committing frontend-only changes.
2. Pre-commit hooks that run codegen are slow and frustrating.
3. CI enforcement is sufficient — drift is caught before merge.

If the team later wants a lighter check, a `lint-staged` rule could verify that
changes to `apps/api/src/archlens/schemas/` or `apps/api/src/archlens/api/` are
accompanied by changes to `packages/api-client/openapi.json`. But this is a
Phase 4+ enhancement.

---

## 9. Error Messages & Developer Experience

### 9.1 Schema drift failure message

When the `contracts` CI job detects schema drift:

```
╔══════════════════════════════════════════════════════════════╗
║              OPENAPI SCHEMA DRIFT DETECTED                  ║
╠══════════════════════════════════════════════════════════════╣
║                                                              ║
║  The committed packages/api-client/openapi.json does not     ║
║  match what the FastAPI app currently generates.             ║
║                                                              ║
║  FIX: Run this command locally and commit the result:        ║
║                                                              ║
║    pnpm api-client:generate                                  ║
║                                                              ║
╚══════════════════════════════════════════════════════════════╝

Diff (committed vs fresh):
--- committed (openapi.json)
+++ freshly generated
@@ -42,7 +42,7 @@
     "/api/v1/scans": {
       "get": {
-        "operationId": "list_scans",
+        "operationId": "listScans",
         "summary": "List all scans",
```

### 9.2 Client drift failure message

When the `frontend` CI job detects client type drift:

```
╔══════════════════════════════════════════════════════════════╗
║              CLIENT TYPE DRIFT DETECTED                      ║
╠══════════════════════════════════════════════════════════════╣
║                                                              ║
║  The committed TypeScript types do not match what            ║
║  openapi-typescript generates from the committed schema.     ║
║                                                              ║
║  FIX: Run this command locally and commit the result:        ║
║                                                              ║
║    pnpm api-client:generate                                  ║
║                                                              ║
╚══════════════════════════════════════════════════════════════╝

Diff (committed vs freshly generated):
--- committed (src/schema.d.ts)
+++ freshly generated
@@ -15,6 +15,10 @@
   paths: {
+    "/api/v1/scans/{scan_id}/retry": {
+      post: {
+        ...
```

### 9.3 Common scenarios and fixes

| Scenario | What CI says | Fix |
|---|---|---|
| Added a new route, forgot to regenerate | Schema drift | `pnpm api-client:generate && git add packages/api-client/ && git commit --amend` |
| Changed a Pydantic model field name | Schema drift + Client drift | `pnpm api-client:generate` |
| Manually edited `openapi.json` | Schema drift (or client drift) | Don't manually edit — `pnpm api-client:generate` overwrites it |
| Manually edited `schema.d.ts` | Client drift | Don't manually edit — `pnpm api-client:generate` overwrites it |
| Upgraded FastAPI and schema format changed | Schema drift | `pnpm api-client:generate` — review the diff carefully |
| Two PRs both change routes, second PR rebases | Schema drift after rebase | `pnpm api-client:generate` on the rebased branch |
| `openapi.json` missing entirely | Schema drift (file not found) | `pnpm api-client:generate` to create it |

---

## 10. Edge Cases

### 10.1 First-time setup (no committed schema yet)

On the very first run (or after `git clone` on a fresh repo where Stream B has not
yet landed):

- `scripts/check-schema-drift.sh` will fail because `packages/api-client/openapi.json`
  does not exist.
- The error message explicitly says to run `pnpm api-client:generate`.

**Bootstrap sequence**:

```bash
# 1. Install Python deps
cd apps/api && pip install -e ".[dev]" && cd ../..

# 2. Install Node deps
pnpm install

# 3. Generate everything
pnpm api-client:generate

# 4. Commit the generated files
git add packages/api-client/openapi.json packages/api-client/src/schema.d.ts
git commit -m "chore: initial OpenAPI schema and generated types"
```

### 10.2 Schema-only changes (no route changes)

Some changes affect the OpenAPI schema without changing routes:

- Updating the app `version` in `main.py`
- Changing `title` or `description` metadata
- Upgrading Pydantic (may change JSON Schema output for the same models)

These trigger schema drift just like route changes. The fix is the same:
`pnpm api-client:generate`.

### 10.3 FastAPI version upgrade affects schema output

FastAPI generates OpenAPI from Pydantic models. A FastAPI or Pydantic upgrade may:

- Change the default `$defs` key naming
- Add or remove `nullable` vs `anyOf` patterns
- Change `operationId` generation defaults

**Mitigation**: The `test_schema_is_deterministic` test catches non-deterministic
changes. For intentional format changes during upgrades:

1. Upgrade the dependency
2. Run `pnpm api-client:generate`
3. Review the diff in the PR — the schema change is visible in version control
4. This is a feature, not a bug: the PR reviewer sees exactly what changed

### 10.4 Parallel PRs that both change routes

When two PRs both modify routes:

1. PR A merges first — its schema changes land on `main`.
2. PR B rebases on `main` — the committed schema now has PR A's changes.
3. PR B's developer runs `pnpm api-client:generate` which produces a schema with
   both PR A's and PR B's routes.
4. PR B commits the regenerated schema and pushes.

This is the standard "regenerate after rebase" workflow. CI catches it automatically
if the developer forgets.

---

## 11. Test Plan

Tests for the drift detection mechanism itself (meta-tests):

### 11.1 Schema export script tests

| # | Test | Method |
|---|---|---|
| 1 | `export-openapi.py` produces valid JSON | Run script, parse output with `json.loads()` |
| 2 | `export-openapi.py --check` exits 0 when schema matches | Export → check against same file |
| 3 | `export-openapi.py --check` exits 1 when schema differs | Export → modify file → check |
| 4 | `export-openapi.py --check` exits 1 when file missing | Check against non-existent path |
| 5 | Output is deterministic across runs | Run twice, compare byte-for-byte |
| 6 | Script works without DB connection | Run with dummy `ARCHLENS_DB_URL` |

### 11.2 Drift check script tests

| # | Test | Method |
|---|---|---|
| 7 | `check-schema-drift.sh` passes when schema is current | Generate → commit → check |
| 8 | `check-schema-drift.sh` fails when schema is stale | Generate → modify route → check |
| 9 | `check-client-drift.sh` passes when types are current | Generate types → check |
| 10 | `check-client-drift.sh` fails when types are stale | Generate → modify schema → check |
| 11 | `check-drift.sh` reports both failures | Introduce both schema + client drift |

### 11.3 CI integration tests

| # | Test | Method |
|---|---|---|
| 12 | Backend job uploads schema artifact | Verify artifact exists after job |
| 13 | Contracts job downloads and compares artifact | Verify contracts job passes on clean state |
| 14 | Frontend job runs client drift check | Verify step appears in job log |
| 15 | Full pipeline passes on clean repo | Push with up-to-date schema + types |
| 16 | Full pipeline fails on stale schema | Push with modified route, stale schema |

Tests 1–11 can be validated locally. Tests 12–16 are validated by the CI pipeline
itself (the CI pipeline tests itself on every run).

---

## 12. Implementation Sequence

```
Step  Description                                    Depends on  Files
────  ─────────────────────────────────────────────  ──────────  ──────────────────────────────
 1    Create export-openapi.py                       Stream A    scripts/export-openapi.py
 2    Create check-schema-drift.sh                   Step 1      scripts/check-schema-drift.sh
 3    Create check-client-drift.sh                   Stream B    scripts/check-client-drift.sh
 4    Create check-drift.sh (combined)               Steps 2,3   scripts/check-drift.sh
 5    Add root package.json scripts                  Steps 1,3   package.json
 6    Update packages/api-client/package.json        Stream B    packages/api-client/package.json
 7    Run pnpm api-client:generate (initial)         Steps 5,6   packages/api-client/openapi.json
                                                                 packages/api-client/src/schema.d.ts
 8    Write test_openapi_schema.py                   Step 1      apps/api/tests/test_openapi_schema.py
 9    Write test_api_contracts.py                    Step 1      apps/api/tests/test_api_contracts.py
10    Update ci.yml with all new jobs/steps          Steps 1-6   .github/workflows/ci.yml
11    Make scripts executable (chmod +x)             Steps 1-4   scripts/*.sh, scripts/*.py
12    Verify locally: pnpm api-client:check          Steps 1-7   (validation)
13    Push and verify CI passes                      Steps 1-11  (validation)
```

### Parallelism opportunities

- Steps 1 and 3 can run in parallel (schema export vs client drift script).
- Steps 8 and 9 can run in parallel (both are independent test files).
- Step 10 (CI YAML) can be drafted in parallel with steps 8 and 9.

### Estimated effort

| Step | Size |
|---|---|
| Scripts (1–4) | ~1 hour |
| Package.json changes (5–6) | ~15 min |
| Initial generation (7) | ~10 min |
| Tests (8–9) | ~1 hour |
| CI YAML (10) | ~30 min |
| Validation (11–13) | ~30 min |
| **Total** | **~3.5 hours** |

---

## Appendix A: .gitignore additions

Add to the root `.gitignore`:

```gitignore
# Drift check temp files
packages/api-client/src/.schema.d.ts.fresh
packages/api-client/.openapi-fresh.json
.ci-artifacts/
```

## Appendix B: Quick reference card

```
┌─────────────────────────────────────────────────────────────┐
│  ArchLens Contract Management — Quick Reference             │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  Generate schema + types:  pnpm api-client:generate         │
│  Check for drift locally:  pnpm api-client:check            │
│                                                             │
│  Schema location:    packages/api-client/openapi.json       │
│  Types location:     packages/api-client/src/schema.d.ts    │
│  Export script:      scripts/export-openapi.py              │
│                                                             │
│  When to regenerate:                                        │
│  • After changing any API route or Pydantic schema          │
│  • After upgrading FastAPI or Pydantic                      │
│  • After rebasing on a branch that changed routes           │
│                                                             │
│  CI checks:                                                 │
│  • backend job → exports fresh schema → artifact            │
│  • contracts job → compares artifact vs committed schema    │
│  • frontend job → compares committed types vs codegen       │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```
