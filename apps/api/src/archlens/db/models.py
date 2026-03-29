"""
Canonical ORM models for ArchLens.

All models match the canonical DDL with errata fixes applied:
- E1: TEXT primary keys (except NodeAlias which uses BIGSERIAL)
- E2: JSONB instead of JSON
- E3: Edge.confidence is TEXT with check constraint
- E5: scan_repo_status (singular table name)
- E6: ScanJob.error_log is JSONB array
- E7: Edge.evidence is JSONB list
- E8: AppSetting.value is JSONB
- E11: NodeAlias unique constraint on (node_id, normalized_alias)
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    MetaData,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

metadata = MetaData(naming_convention=NAMING_CONVENTION)


class Base(DeclarativeBase):
    metadata = metadata


class Node(Base):
    __tablename__ = "nodes"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    type: Mapped[str] = mapped_column(String(100), index=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    repo_id: Mapped[str | None] = mapped_column(
        ForeignKey("nodes.id", ondelete="SET NULL"), index=True, nullable=True
    )
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, default=dict, server_default=sa.text("'{}'::jsonb"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    aliases: Mapped[list["NodeAlias"]] = relationship(back_populates="node")


class NodeAlias(Base):
    __tablename__ = "node_aliases"
    __table_args__ = (
        CheckConstraint(
            "source IN ('canonical', 'config', 'repo', 'module', 'match-rule', 'manual')",
            name="source_check",
        ),
        UniqueConstraint(
            "node_id", "normalized_alias", name="uq_node_aliases_node_id_normalized_alias"
        ),
    )

    # E1 exception: NodeAlias.id uses BIGSERIAL (auto-increment integer) per canonical DDL
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    node_id: Mapped[str] = mapped_column(
        ForeignKey("nodes.id", ondelete="CASCADE"), index=True
    )
    alias: Mapped[str] = mapped_column(String(255), nullable=False)
    normalized_alias: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    source: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    node: Mapped["Node"] = relationship(back_populates="aliases")


class ScanJob(Base):
    __tablename__ = "scan_jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed', 'partial')",
            name="status_check",
        ),
        CheckConstraint(
            "trigger_type IN ('manual', 'scheduled', 'retry')",
            name="trigger_type_check",
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(50), index=True, nullable=False, server_default=sa.text("'queued'")
    )
    trigger_type: Mapped[str] = mapped_column(
        String(50), nullable=False, server_default=sa.text("'manual'")
    )
    parameters: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default=sa.text("'{}'::jsonb"), nullable=False
    )
    total_repos: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    scanned: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_log: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default=sa.text("'[]'::jsonb"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    repo_statuses: Mapped[list["ScanRepoStatus"]] = relationship(back_populates="scan_job")


class ScanRepoStatus(Base):
    __tablename__ = "scan_repo_status"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed')",
            name="status_check",
        ),
        CheckConstraint(
            "retries >= 0 AND retries <= 3",
            name="retries_check",
        ),
        UniqueConstraint(
            "scan_job_id",
            "project_key",
            "repo_slug",
            name="uq_scan_repo_status_job_repo",
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    scan_job_id: Mapped[str] = mapped_column(
        ForeignKey("scan_jobs.id", ondelete="CASCADE"), index=True
    )
    repo_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    project_key: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    repo_slug: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    repo_name: Mapped[str] = mapped_column(String(255), nullable=False)
    branch: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(
        String(50), nullable=False, index=True, server_default=sa.text("'queued'")
    )
    error_msg: Mapped[str | None] = mapped_column(Text, nullable=True)
    warnings: Mapped[list[str]] = mapped_column(
        JSONB, default=list, server_default=sa.text("'[]'::jsonb"), nullable=False
    )
    retries: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False, server_default=sa.text("0")
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    scan_job: Mapped["ScanJob"] = relationship(back_populates="repo_statuses")


class Edge(Base):
    __tablename__ = "edges"
    __table_args__ = (
        CheckConstraint(
            "type IN ('CONTAINS', 'CALLS', 'USES_DB', 'PUBLISHES_TO', "
            "'CONSUMES_FROM', 'USES_CLOUD_RESOURCE')",
            name="type_check",
        ),
        CheckConstraint(
            "status IN ('discovered', 'confirmed', 'rejected')",
            name="status_check",
        ),
        CheckConstraint(
            "confidence IN ('high', 'medium', 'low')",
            name="confidence_check",
        ),
        UniqueConstraint(
            "source_id",
            "target_id",
            "type",
            name="uq_edges_source_target_type",
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    source_id: Mapped[str] = mapped_column(
        ForeignKey("nodes.id", ondelete="CASCADE"), index=True
    )
    target_id: Mapped[str] = mapped_column(
        ForeignKey("nodes.id", ondelete="CASCADE"), index=True
    )
    type: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    confidence: Mapped[str] = mapped_column(String(10), nullable=False)
    evidence: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default=sa.text("'[]'::jsonb"), nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(50), index=True, nullable=False, server_default=sa.text("'discovered'")
    )
    first_seen_scan_id: Mapped[str | None] = mapped_column(
        ForeignKey("scan_jobs.id"), nullable=True
    )
    last_seen_scan_id: Mapped[str | None] = mapped_column(
        ForeignKey("scan_jobs.id"), nullable=True
    )
    curation_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    curated_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    curated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, default=dict, server_default=sa.text("'{}'::jsonb"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    source: Mapped[Node] = relationship(foreign_keys=[source_id])
    target: Mapped[Node] = relationship(foreign_keys=[target_id])


class AppSetting(Base):
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(255), primary_key=True)
    value: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default=sa.text("'{}'::jsonb"), nullable=False
    )
    is_encrypted: Mapped[bool] = mapped_column(default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
