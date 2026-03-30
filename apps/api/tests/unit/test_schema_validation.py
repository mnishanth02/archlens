"""Unit tests for Phase 3 schema additions."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from archlens.schemas.graph import GraphQueryParams, SubgraphResponse


class TestGraphQueryParams:
    def test_default_max_nodes(self):
        params = GraphQueryParams()
        assert params.max_nodes == 250

    def test_max_nodes_upper_bound(self):
        with pytest.raises(ValidationError):
            GraphQueryParams(max_nodes=501)

    def test_max_nodes_lower_bound(self):
        with pytest.raises(ValidationError):
            GraphQueryParams(max_nodes=0)

    def test_max_nodes_valid(self):
        params = GraphQueryParams(max_nodes=100)
        assert params.max_nodes == 100

    def test_include_evidence_default_false(self):
        params = GraphQueryParams()
        assert params.include_evidence is False


class TestSubgraphResponse:
    def test_truncated_defaults(self):
        resp = SubgraphResponse(nodes=[], edges=[])
        assert resp.truncated is False
        assert resp.total_nodes_matched == 0

    def test_truncated_fields(self):
        resp = SubgraphResponse(
            nodes=[], edges=[], truncated=True, total_nodes_matched=500
        )
        assert resp.truncated is True
        assert resp.total_nodes_matched == 500
