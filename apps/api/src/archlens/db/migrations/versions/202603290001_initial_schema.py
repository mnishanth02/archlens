"""Initial schema

Revision ID: 202603290001
Revises:
Create Date: 2026-03-29 00:01:00.000000

All errata applied:
- E1: TEXT primary keys (except node_aliases.id which is BIGSERIAL)
- E2: JSONB instead of JSON
- E3: Edge.confidence is TEXT with check constraint
- E5: scan_repo_status (singular table name)
- E6: ScanJob.error_log is JSONB array
- E7: Edge.evidence is JSONB list
- E8: AppSetting.value is JSONB
- E11: NodeAlias unique constraint on (node_id, normalized_alias)
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "202603290001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # -- Trigger function for updated_at columns --
    op.execute(
        """
        CREATE OR REPLACE FUNCTION update_updated_at_column()
        RETURNS TRIGGER AS $$
        BEGIN
            NEW.updated_at = NOW();
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )

    # -- nodes --
    op.create_table(
        "nodes",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("type", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("repo_id", sa.String(length=255), nullable=True),
        sa.Column("metadata", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_nodes_type", "nodes", ["type"])
    op.create_index("ix_nodes_name", "nodes", ["name"])
    op.create_index("ix_nodes_repo_id", "nodes", ["repo_id"])

    op.execute(
        """
        CREATE TRIGGER trg_nodes_updated_at
        BEFORE UPDATE ON nodes
        FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
        """
    )

    # -- node_aliases --
    op.create_table(
        "node_aliases",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "node_id",
            sa.Text(),
            sa.ForeignKey("nodes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("alias", sa.String(length=255), nullable=False),
        sa.Column("normalized_alias", sa.String(length=255), nullable=False),
        sa.Column("source", sa.String(length=100), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "source IN ('manifest', 'import', 'annotation', 'manual')",
            name="ck_node_aliases_source_check",
        ),
    )
    op.create_index("ix_node_aliases_node_id", "node_aliases", ["node_id"])
    op.create_index("ix_node_aliases_normalized_alias", "node_aliases", ["normalized_alias"])
    op.create_unique_constraint(
        "uq_node_aliases_node_id_normalized_alias",
        "node_aliases",
        ["node_id", "normalized_alias"],
    )

    # -- scan_jobs --
    op.create_table(
        "scan_jobs",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column(
            "status",
            sa.String(length=50),
            nullable=False,
            server_default=sa.text("'pending'"),
        ),
        sa.Column(
            "trigger_type",
            sa.String(length=50),
            nullable=False,
            server_default=sa.text("'manual'"),
        ),
        sa.Column("parameters", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("total_repos", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("scanned", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("failed", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("error_log", JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'running', 'completed', 'failed', 'cancelled')",
            name="ck_scan_jobs_status_check",
        ),
        sa.CheckConstraint(
            "trigger_type IN ('manual', 'scheduled', 'webhook')",
            name="ck_scan_jobs_trigger_type_check",
        ),
    )
    op.create_index("ix_scan_jobs_status", "scan_jobs", ["status"])

    op.execute(
        """
        CREATE TRIGGER trg_scan_jobs_updated_at
        BEFORE UPDATE ON scan_jobs
        FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
        """
    )

    # -- scan_repo_status (E5: singular table name) --
    op.create_table(
        "scan_repo_status",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column(
            "scan_job_id",
            sa.Text(),
            sa.ForeignKey("scan_jobs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("repo_id", sa.String(length=255), nullable=False),
        sa.Column("project_key", sa.String(length=255), nullable=False),
        sa.Column("repo_slug", sa.String(length=255), nullable=False),
        sa.Column("repo_name", sa.String(length=255), nullable=False),
        sa.Column("branch", sa.String(length=255), nullable=True),
        sa.Column(
            "status",
            sa.String(length=50),
            nullable=False,
            server_default=sa.text("'pending'"),
        ),
        sa.Column("error_msg", sa.Text(), nullable=True),
        sa.Column("warnings", JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("retries", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'cloning', 'scanning', 'done', 'error')",
            name="ck_scan_repo_status_status_check",
        ),
    )
    op.create_index("ix_scan_repo_status_scan_job_id", "scan_repo_status", ["scan_job_id"])
    op.create_index("ix_scan_repo_status_repo_id", "scan_repo_status", ["repo_id"])
    op.create_index("ix_scan_repo_status_project_key", "scan_repo_status", ["project_key"])
    op.create_index("ix_scan_repo_status_repo_slug", "scan_repo_status", ["repo_slug"])
    op.create_index("ix_scan_repo_status_status", "scan_repo_status", ["status"])
    op.create_unique_constraint(
        "uq_scan_repo_status_job_repo",
        "scan_repo_status",
        ["scan_job_id", "project_key", "repo_slug"],
    )

    op.execute(
        """
        CREATE TRIGGER trg_scan_repo_status_updated_at
        BEFORE UPDATE ON scan_repo_status
        FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
        """
    )

    # -- edges --
    op.create_table(
        "edges",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column(
            "source_id",
            sa.Text(),
            sa.ForeignKey("nodes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "target_id",
            sa.Text(),
            sa.ForeignKey("nodes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("type", sa.String(length=100), nullable=False),
        sa.Column("confidence", sa.String(length=10), nullable=False),
        sa.Column("evidence", JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column(
            "status",
            sa.String(length=50),
            nullable=False,
            server_default=sa.text("'active'"),
        ),
        sa.Column("first_seen_scan_id", sa.Text(), sa.ForeignKey("scan_jobs.id"), nullable=True),
        sa.Column("last_seen_scan_id", sa.Text(), sa.ForeignKey("scan_jobs.id"), nullable=True),
        sa.Column("curation_note", sa.Text(), nullable=True),
        sa.Column("curated_by", sa.String(length=255), nullable=True),
        sa.Column("curated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("metadata", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "confidence IN ('high', 'medium', 'low')",
            name="ck_edges_confidence_check",
        ),
        sa.CheckConstraint(
            "type IN ('calls', 'publishes', 'subscribes', 'connects', 'depends_on')",
            name="ck_edges_type_check",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'removed', 'suspected')",
            name="ck_edges_status_check",
        ),
    )
    op.create_index("ix_edges_source_id", "edges", ["source_id"])
    op.create_index("ix_edges_target_id", "edges", ["target_id"])
    op.create_index("ix_edges_type", "edges", ["type"])
    op.create_index("ix_edges_status", "edges", ["status"])
    op.create_unique_constraint(
        "uq_edges_source_target_type",
        "edges",
        ["source_id", "target_id", "type"],
    )

    op.execute(
        """
        CREATE TRIGGER trg_edges_updated_at
        BEFORE UPDATE ON edges
        FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
        """
    )

    # -- app_settings --
    op.create_table(
        "app_settings",
        sa.Column("key", sa.String(length=255), primary_key=True),
        sa.Column("value", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("is_encrypted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )

    op.execute(
        """
        CREATE TRIGGER trg_app_settings_updated_at
        BEFORE UPDATE ON app_settings
        FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
        """
    )


def downgrade() -> None:
    # Drop triggers first
    op.execute("DROP TRIGGER IF EXISTS trg_app_settings_updated_at ON app_settings;")
    op.execute("DROP TRIGGER IF EXISTS trg_edges_updated_at ON edges;")
    op.execute("DROP TRIGGER IF EXISTS trg_scan_repo_status_updated_at ON scan_repo_status;")
    op.execute("DROP TRIGGER IF EXISTS trg_scan_jobs_updated_at ON scan_jobs;")
    op.execute("DROP TRIGGER IF EXISTS trg_nodes_updated_at ON nodes;")

    # Drop indexes
    op.drop_constraint("uq_edges_source_target_type", "edges", type_="unique")
    op.drop_index("ix_edges_status", table_name="edges")
    op.drop_index("ix_edges_type", table_name="edges")
    op.drop_index("ix_edges_target_id", table_name="edges")
    op.drop_index("ix_edges_source_id", table_name="edges")

    op.drop_constraint("uq_scan_repo_status_job_repo", "scan_repo_status", type_="unique")
    op.drop_index("ix_scan_repo_status_status", table_name="scan_repo_status")
    op.drop_index("ix_scan_repo_status_repo_slug", table_name="scan_repo_status")
    op.drop_index("ix_scan_repo_status_project_key", table_name="scan_repo_status")
    op.drop_index("ix_scan_repo_status_repo_id", table_name="scan_repo_status")
    op.drop_index("ix_scan_repo_status_scan_job_id", table_name="scan_repo_status")

    op.drop_index("ix_scan_jobs_status", table_name="scan_jobs")

    op.drop_constraint(
        "uq_node_aliases_node_id_normalized_alias", "node_aliases", type_="unique"
    )
    op.drop_index("ix_node_aliases_normalized_alias", table_name="node_aliases")
    op.drop_index("ix_node_aliases_node_id", table_name="node_aliases")

    op.drop_index("ix_nodes_repo_id", table_name="nodes")
    op.drop_index("ix_nodes_name", table_name="nodes")
    op.drop_index("ix_nodes_type", table_name="nodes")

    # Drop tables in reverse dependency order
    op.drop_table("app_settings")
    op.drop_table("edges")
    op.drop_table("scan_repo_status")
    op.drop_table("scan_jobs")
    op.drop_table("node_aliases")
    op.drop_table("nodes")

    # Drop trigger function
    op.execute("DROP FUNCTION IF EXISTS update_updated_at_column();")
