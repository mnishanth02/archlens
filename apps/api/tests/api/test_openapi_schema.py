"""Tests for OpenAPI schema contract validation."""
from __future__ import annotations

from fastapi import FastAPI


class TestOpenAPISchema:
    def test_sse_excluded(self, app: FastAPI):
        schema = app.openapi()
        assert "/api/v1/scans/{scan_id}/events" not in schema["paths"]

    def test_all_operation_ids_unique(self, app: FastAPI):
        schema = app.openapi()
        op_ids = [
            schema["paths"][p][m].get("operationId")
            for p in schema["paths"]
            for m in schema["paths"][p]
            if m in ("get", "post", "put", "patch", "delete")
        ]
        assert len(op_ids) == len(set(op_ids)), (
            f"Duplicate: {[x for x in op_ids if op_ids.count(x) > 1]}"
        )

    def test_single_tag_per_route(self, app: FastAPI):
        schema = app.openapi()
        for path, methods in schema["paths"].items():
            for method, details in methods.items():
                if method in ("get", "post", "put", "patch", "delete"):
                    tags = details.get("tags", [])
                    assert len(tags) == 1, f"{method.upper()} {path} has {len(tags)} tags"

    def test_export_endpoints_have_binary_response(self, app: FastAPI):
        schema = app.openapi()
        export_paths = [p for p in schema["paths"] if "/export/" in p]
        assert len(export_paths) >= 3
        for p in export_paths:
            get_op = schema["paths"][p].get("get", {})
            responses = get_op.get("responses", {})
            assert "200" in responses, f"{p} missing 200 response"

    def test_openapi_tags_present(self, app: FastAPI):
        schema = app.openapi()
        tag_names = [t["name"] for t in schema.get("tags", [])]
        expected = [
            "health",
            "auth",
            "settings",
            "bitbucket",
            "scans",
            "nodes",
            "edges",
            "graph",
            "export",
        ]
        for t in expected:
            assert t in tag_names, f"Missing tag: {t}"

    def test_evidence_truncation_fields_in_schema(self, app: FastAPI):
        """Verify EdgeOut schema includes evidence_count and evidence_preview."""
        schema = app.openapi()
        components = schema.get("components", {}).get("schemas", {})
        edge_out = components.get("EdgeOut", {})
        props = edge_out.get("properties", {})
        assert "evidence_count" in props
        assert "evidence_preview" in props

    def test_subgraph_response_includes_truncation(self, app: FastAPI):
        """Verify SubgraphResponse has truncated and total_nodes_matched."""
        schema = app.openapi()
        components = schema.get("components", {}).get("schemas", {})
        subgraph = components.get("SubgraphResponse", {})
        props = subgraph.get("properties", {})
        assert "truncated" in props
        assert "total_nodes_matched" in props

    def test_export_graph_max_nodes_parameter(self, app: FastAPI):
        """Verify graph export exposes a larger max_nodes query parameter."""
        schema = app.openapi()
        parameters = schema["paths"]["/api/v1/export/graph"]["get"]["parameters"]
        max_nodes_param = next(param for param in parameters if param["name"] == "max_nodes")

        assert max_nodes_param["schema"]["default"] == 10000
        assert max_nodes_param["schema"]["minimum"] == 1
        assert max_nodes_param["schema"]["maximum"] == 50000
