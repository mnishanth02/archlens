"""OpenAPI schema configuration for codegen-friendly output."""
from __future__ import annotations

import re

from fastapi.routing import APIRoute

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
    """Generate operation IDs in the format `tag-name` for codegen."""
    tag = route.tags[0] if route.tags else "default"
    normalized_tag = re.sub(r"[^a-z0-9]+", "-", tag.lower()).strip("-")
    normalized_name = re.sub(r"[^a-z0-9]+", "-", route.name.lower()).strip("-")
    return f"{normalized_tag}-{normalized_name}"
