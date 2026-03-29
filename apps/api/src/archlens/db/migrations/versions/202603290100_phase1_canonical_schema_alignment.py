"""Phase 1 – canonical schema alignment

Revision ID: 202603290100
Revises: 202603290001
Create Date: 2026-03-29 01:00:00.000000

Aligns enum values, CHECK constraints, defaults, and indexes to the
Phase 1 canonical schema.
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "202603290100"
down_revision = "202603290001"
branch_labels = None
depends_on = None


# ---------------------------------------------------------------------------
# Upgrade
# ---------------------------------------------------------------------------


def upgrade() -> None:
    # ── 1. Drop old CHECK constraints ─────────────────────────────────────
    op.drop_constraint("ck_node_aliases_source_check", "node_aliases", type_="check")
    op.drop_constraint("ck_scan_jobs_status_check", "scan_jobs", type_="check")
    op.drop_constraint("ck_scan_jobs_trigger_type_check", "scan_jobs", type_="check")
    op.drop_constraint("ck_scan_repo_status_status_check", "scan_repo_status", type_="check")
    op.drop_constraint("ck_edges_type_check", "edges", type_="check")
    op.drop_constraint("ck_edges_status_check", "edges", type_="check")

    # ── 2. Data-value mapping (safe on empty DB) ──────────────────────────

    # scan_jobs.status
    op.execute("UPDATE scan_jobs SET status = 'queued' WHERE status = 'pending'")
    op.execute("UPDATE scan_jobs SET status = 'succeeded' WHERE status = 'completed'")
    op.execute("UPDATE scan_jobs SET status = 'failed' WHERE status = 'cancelled'")

    # scan_jobs.trigger_type
    op.execute("UPDATE scan_jobs SET trigger_type = 'retry' WHERE trigger_type = 'webhook'")

    # scan_repo_status.status
    op.execute("UPDATE scan_repo_status SET status = 'queued' WHERE status = 'pending'")
    op.execute(
        "UPDATE scan_repo_status SET status = 'running' "
        "WHERE status IN ('cloning', 'scanning')"
    )
    op.execute("UPDATE scan_repo_status SET status = 'succeeded' WHERE status = 'done'")
    op.execute("UPDATE scan_repo_status SET status = 'failed' WHERE status = 'error'")

    # edges.type  (lowercase → UPPER_CASE)
    op.execute("UPDATE edges SET type = 'CALLS' WHERE type = 'calls'")
    op.execute("UPDATE edges SET type = 'PUBLISHES_TO' WHERE type = 'publishes'")
    op.execute("UPDATE edges SET type = 'CONSUMES_FROM' WHERE type = 'subscribes'")
    op.execute("UPDATE edges SET type = 'USES_DB' WHERE type = 'connects'")
    op.execute("UPDATE edges SET type = 'CONTAINS' WHERE type = 'depends_on'")

    # edges.status
    op.execute("UPDATE edges SET status = 'discovered' WHERE status = 'active'")
    op.execute("UPDATE edges SET status = 'rejected' WHERE status = 'removed'")
    op.execute("UPDATE edges SET status = 'discovered' WHERE status = 'suspected'")

    # node_aliases.source
    op.execute("UPDATE node_aliases SET source = 'canonical' WHERE source = 'manifest'")
    op.execute("UPDATE node_aliases SET source = 'config' WHERE source = 'import'")
    op.execute("UPDATE node_aliases SET source = 'repo' WHERE source = 'annotation'")
    # 'manual' stays as 'manual'

    # ── 3. Alter column types / defaults ──────────────────────────────────

    # scan_jobs.name: VARCHAR(255) NOT NULL → TEXT NULL
    op.alter_column(
        "scan_jobs",
        "name",
        existing_type=sa.String(255),
        type_=sa.Text(),
        nullable=True,
    )

    # scan_jobs.status default: 'pending' → 'queued'
    op.alter_column(
        "scan_jobs",
        "status",
        existing_type=sa.String(50),
        server_default=sa.text("'queued'"),
    )

    # scan_repo_status.status default: 'pending' → 'queued'
    op.alter_column(
        "scan_repo_status",
        "status",
        existing_type=sa.String(50),
        server_default=sa.text("'queued'"),
    )

    # edges.status default: 'active' → 'discovered'
    op.alter_column(
        "edges",
        "status",
        existing_type=sa.String(50),
        server_default=sa.text("'discovered'"),
    )

    # ── 4. New CHECK constraints ──────────────────────────────────────────
    op.create_check_constraint(
        "ck_scan_jobs_status_check",
        "scan_jobs",
        "status IN ('queued', 'running', 'succeeded', 'failed', 'partial')",
    )
    op.create_check_constraint(
        "ck_scan_jobs_trigger_type_check",
        "scan_jobs",
        "trigger_type IN ('manual', 'scheduled', 'retry')",
    )
    op.create_check_constraint(
        "ck_scan_repo_status_status_check",
        "scan_repo_status",
        "status IN ('queued', 'running', 'succeeded', 'failed')",
    )
    op.create_check_constraint(
        "ck_edges_type_check",
        "edges",
        "type IN ('CONTAINS', 'CALLS', 'USES_DB', 'PUBLISHES_TO', "
        "'CONSUMES_FROM', 'USES_CLOUD_RESOURCE')",
    )
    op.create_check_constraint(
        "ck_edges_status_check",
        "edges",
        "status IN ('discovered', 'confirmed', 'rejected')",
    )
    op.create_check_constraint(
        "ck_node_aliases_source_check",
        "node_aliases",
        "source IN ('canonical', 'config', 'repo', 'module', 'match-rule', 'manual')",
    )
    op.create_check_constraint(
        "ck_scan_repo_status_retries_check",
        "scan_repo_status",
        "retries >= 0 AND retries <= 3",
    )

    # ── 5. Missing indexes ────────────────────────────────────────────────
    op.execute("CREATE INDEX idx_nodes_name_lower ON nodes (lower(name))")
    op.create_index("idx_edges_confidence", "edges", ["confidence"])

    # ── 6. Self-referential FK on nodes.repo_id ───────────────────────────
    op.create_foreign_key(
        "fk_nodes_repo_id_nodes",
        "nodes",
        "nodes",
        ["repo_id"],
        ["id"],
        ondelete="SET NULL",
    )


# ---------------------------------------------------------------------------
# Downgrade
# ---------------------------------------------------------------------------


def downgrade() -> None:
    # ── 6. Remove self-referential FK ─────────────────────────────────────
    op.drop_constraint("fk_nodes_repo_id_nodes", "nodes", type_="foreignkey")

    # ── 5. Remove added indexes ───────────────────────────────────────────
    op.drop_index("idx_edges_confidence", table_name="edges")
    op.drop_index("idx_nodes_name_lower", table_name="nodes")

    # ── 4. Drop new CHECK constraints ─────────────────────────────────────
    op.drop_constraint("ck_scan_repo_status_retries_check", "scan_repo_status", type_="check")
    op.drop_constraint("ck_node_aliases_source_check", "node_aliases", type_="check")
    op.drop_constraint("ck_edges_status_check", "edges", type_="check")
    op.drop_constraint("ck_edges_type_check", "edges", type_="check")
    op.drop_constraint("ck_scan_repo_status_status_check", "scan_repo_status", type_="check")
    op.drop_constraint("ck_scan_jobs_trigger_type_check", "scan_jobs", type_="check")
    op.drop_constraint("ck_scan_jobs_status_check", "scan_jobs", type_="check")

    # ── 3. Restore column types / defaults ────────────────────────────────
    op.alter_column(
        "edges",
        "status",
        existing_type=sa.String(50),
        server_default=sa.text("'active'"),
    )
    op.alter_column(
        "scan_repo_status",
        "status",
        existing_type=sa.String(50),
        server_default=sa.text("'pending'"),
    )
    op.alter_column(
        "scan_jobs",
        "status",
        existing_type=sa.String(50),
        server_default=sa.text("'pending'"),
    )
    op.alter_column(
        "scan_jobs",
        "name",
        existing_type=sa.Text(),
        type_=sa.String(255),
        nullable=False,
    )

    # ── 2. Reverse data-value mapping ─────────────────────────────────────

    # node_aliases.source
    op.execute("UPDATE node_aliases SET source = 'annotation' WHERE source = 'repo'")
    op.execute("UPDATE node_aliases SET source = 'import' WHERE source = 'config'")
    op.execute("UPDATE node_aliases SET source = 'manifest' WHERE source = 'canonical'")

    # edges.status
    op.execute("UPDATE edges SET status = 'active' WHERE status = 'discovered'")
    op.execute("UPDATE edges SET status = 'removed' WHERE status = 'rejected'")
    # note: 'confirmed' has no old equivalent; map back to 'active'
    op.execute("UPDATE edges SET status = 'active' WHERE status = 'confirmed'")

    # edges.type
    op.execute("UPDATE edges SET type = 'depends_on' WHERE type = 'CONTAINS'")
    op.execute("UPDATE edges SET type = 'connects' WHERE type = 'USES_DB'")
    op.execute("UPDATE edges SET type = 'subscribes' WHERE type = 'CONSUMES_FROM'")
    op.execute("UPDATE edges SET type = 'publishes' WHERE type = 'PUBLISHES_TO'")
    op.execute("UPDATE edges SET type = 'calls' WHERE type = 'CALLS'")
    # USES_CLOUD_RESOURCE has no old equivalent; map to 'connects'
    op.execute("UPDATE edges SET type = 'connects' WHERE type = 'USES_CLOUD_RESOURCE'")

    # scan_repo_status.status
    op.execute("UPDATE scan_repo_status SET status = 'error' WHERE status = 'failed'")
    op.execute("UPDATE scan_repo_status SET status = 'done' WHERE status = 'succeeded'")
    op.execute("UPDATE scan_repo_status SET status = 'scanning' WHERE status = 'running'")
    op.execute("UPDATE scan_repo_status SET status = 'pending' WHERE status = 'queued'")

    # scan_jobs.trigger_type
    op.execute("UPDATE scan_jobs SET trigger_type = 'webhook' WHERE trigger_type = 'retry'")

    # scan_jobs.status
    op.execute("UPDATE scan_jobs SET status = 'completed' WHERE status = 'succeeded'")
    op.execute("UPDATE scan_jobs SET status = 'pending' WHERE status = 'queued'")
    # 'partial' has no old equivalent; map to 'failed'
    op.execute("UPDATE scan_jobs SET status = 'failed' WHERE status = 'partial'")

    # ── 1. Restore old CHECK constraints ──────────────────────────────────
    op.create_check_constraint(
        "ck_node_aliases_source_check",
        "node_aliases",
        "source IN ('manifest', 'import', 'annotation', 'manual')",
    )
    op.create_check_constraint(
        "ck_scan_jobs_status_check",
        "scan_jobs",
        "status IN ('pending', 'running', 'completed', 'failed', 'cancelled')",
    )
    op.create_check_constraint(
        "ck_scan_jobs_trigger_type_check",
        "scan_jobs",
        "trigger_type IN ('manual', 'scheduled', 'webhook')",
    )
    op.create_check_constraint(
        "ck_scan_repo_status_status_check",
        "scan_repo_status",
        "status IN ('pending', 'cloning', 'scanning', 'done', 'error')",
    )
    op.create_check_constraint(
        "ck_edges_type_check",
        "edges",
        "type IN ('calls', 'publishes', 'subscribes', 'connects', 'depends_on')",
    )
    op.create_check_constraint(
        "ck_edges_status_check",
        "edges",
        "status IN ('active', 'removed', 'suspected')",
    )
