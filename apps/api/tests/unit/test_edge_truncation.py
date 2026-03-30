"""Unit tests for EdgeOut evidence truncation."""
from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import MagicMock

from archlens.schemas.graph import EdgeOut


def _make_mock_edge(evidence_count: int = 5) -> MagicMock:
    """Create a mock Edge ORM object with N evidence items."""
    edge = MagicMock()
    edge.id = "edge:a->b:calls"
    edge.source_id = "svc:a"
    edge.target_id = "svc:b"
    edge.type = "calls"
    edge.confidence = "high"
    edge.evidence = [
        {"kind": "import", "file": f"file{i}.py", "locator": f"L{i}"}
        for i in range(evidence_count)
    ]
    edge.status = "active"
    edge.first_seen_scan_id = "scan-1"
    edge.last_seen_scan_id = "scan-2"
    edge.curation_note = None
    edge.curated_by = None
    edge.curated_at = None
    edge.metadata_json = {}
    edge.evidence_count = 0
    edge.evidence_preview = []
    edge.created_at = datetime(2024, 1, 1, tzinfo=UTC)
    edge.updated_at = datetime(2024, 1, 1, tzinfo=UTC)
    return edge


class TestFromOrmTruncated:
    def test_truncated_hides_full_evidence(self):
        edge = _make_mock_edge(5)
        result = EdgeOut.from_orm_truncated(edge, include_evidence=False)
        assert result.evidence is None
        assert result.evidence_count == 5
        assert len(result.evidence_preview) == 2  # default preview_limit

    def test_include_evidence_returns_full(self):
        edge = _make_mock_edge(5)
        result = EdgeOut.from_orm_truncated(edge, include_evidence=True)
        assert result.evidence is not None
        assert len(result.evidence) == 5
        assert result.evidence_count == 5

    def test_preview_limit_custom(self):
        edge = _make_mock_edge(10)
        result = EdgeOut.from_orm_truncated(edge, include_evidence=False, preview_limit=3)
        assert len(result.evidence_preview) == 3
        assert result.evidence_count == 10

    def test_empty_evidence(self):
        edge = _make_mock_edge(0)
        result = EdgeOut.from_orm_truncated(edge, include_evidence=False)
        assert result.evidence is None
        assert result.evidence_count == 0
        assert result.evidence_preview == []

    def test_evidence_count_always_set(self):
        edge = _make_mock_edge(7)
        result = EdgeOut.from_orm_truncated(edge, include_evidence=True)
        assert result.evidence_count == 7
        assert len(result.evidence_preview) == 2

    def test_preview_with_fewer_than_limit(self):
        edge = _make_mock_edge(1)
        result = EdgeOut.from_orm_truncated(edge, include_evidence=False)
        assert len(result.evidence_preview) == 1
        assert result.evidence_count == 1
