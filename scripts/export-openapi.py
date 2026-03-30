#!/usr/bin/env python
"""Export the OpenAPI schema to a JSON file for client codegen."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

os.environ.setdefault("ARCHLENS_DB_URL", "sqlite+aiosqlite:///stub")
os.environ.setdefault("ARCHLENS_MIGRATION_DB_URL", "sqlite:///stub")
os.environ.setdefault("ARCHLENS_APP_TOKEN", "export-only-stub-token")
os.environ.setdefault(
    "ARCHLENS_SETTINGS_ENCRYPTION_KEY",
    "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=",
)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "apps" / "api" / "src"))
from archlens.main import create_app  # noqa: E402


def main() -> None:
    dest = Path(__file__).resolve().parent.parent / "packages" / "api-client" / "openapi.json"
    app = create_app()
    schema = app.openapi()
    dest.write_text(json.dumps(schema, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {dest} ({len(schema['paths'])} paths)")


if __name__ == "__main__":
    main()
