"""Contract tests — validate the OpenAPI schema meets documented expectations.

These tests run without a database and verify the schema shape, operation IDs,
tags, and response structures that the frontend relies on.
"""
from __future__ import annotations

from fastapi import FastAPI

EXPECTED_OPERATION_IDS = [
    "health-live",
    "health-ready",
    "auth-token",
    "auth-me",
    "settings-get-bitbucket",
    "settings-update-bitbucket",
    "settings-test-bitbucket",
    "bitbucket-list-projects",
    "bitbucket-list-repos",
    "scans-create",
    "scans-list",
    "scans-get",
    "scans-list-repos",
    "scans-retry",
    "nodes-list",
    "nodes-get",
    "nodes-neighbors",
    "edges-list",
    "edges-get",
    "edges-curate",
    "graph-subgraph",
    "export-nodes",
    "export-edges",
    "export-graph",
]


class TestAPIContract:
    """Verify the OpenAPI schema matches the contract the frontend depends on."""

    def test_all_expected_operation_ids_present(self, app: FastAPI):
        schema = app.openapi()
        actual_ids = set()
        for path_methods in schema["paths"].values():
            for method_detail in path_methods.values():
                if isinstance(method_detail, dict) and "operationId" in method_detail:
                    actual_ids.add(method_detail["operationId"])
        for op_id in EXPECTED_OPERATION_IDS:
            assert op_id in actual_ids, f"Missing operation ID: {op_id}"

    def test_no_unexpected_operation_ids(self, app: FastAPI):
        """Guard against accidentally added endpoints."""
        schema = app.openapi()
        actual_ids = set()
        for path_methods in schema["paths"].values():
            for method_detail in path_methods.values():
                if isinstance(method_detail, dict) and "operationId" in method_detail:
                    actual_ids.add(method_detail["operationId"])
        expected_set = set(EXPECTED_OPERATION_IDS)
        unexpected = actual_ids - expected_set
        assert not unexpected, f"Unexpected operation IDs: {unexpected}"

    def test_sse_excluded_from_schema(self, app: FastAPI):
        schema = app.openapi()
        for path in schema["paths"]:
            assert "events" not in path, f"SSE endpoint should be excluded: {path}"

    def test_edge_out_has_truncation_fields(self, app: FastAPI):
        schema = app.openapi()
        edge_out = schema["components"]["schemas"]["EdgeOut"]["properties"]
        assert "evidence_count" in edge_out
        assert "evidence_preview" in edge_out

    def test_subgraph_response_has_pagination_fields(self, app: FastAPI):
        schema = app.openapi()
        subgraph = schema["components"]["schemas"]["SubgraphResponse"]["properties"]
        assert "truncated" in subgraph
        assert "total_nodes_matched" in subgraph

    def test_export_endpoints_have_binary_responses(self, app: FastAPI):
        schema = app.openapi()
        export_paths = [
            "/api/v1/export/nodes",
            "/api/v1/export/edges",
            "/api/v1/export/graph",
        ]
        for path in export_paths:
            assert path in schema["paths"], f"Missing export path: {path}"
            get_op = schema["paths"][path]["get"]
            assert "200" in get_op["responses"]

    def test_all_routes_have_single_tag(self, app: FastAPI):
        schema = app.openapi()
        for path, methods in schema["paths"].items():
            for method, detail in methods.items():
                if isinstance(detail, dict) and "tags" in detail:
                    assert len(detail["tags"]) == 1, (
                        f"{method.upper()} {path} has {len(detail['tags'])} tags"
                    )
