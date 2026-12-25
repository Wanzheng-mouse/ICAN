"""2026-08-16_0012_scenario_provenance.py — Scenario 上游追溯字段（generation_job_id / analysis_version）

Revision ID: 20260816_0012
Revises: 20260808_0011
"""

from alembic import op
import sqlalchemy as sa


revision = "20260816_0012"
down_revision = "20260808_0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    tables = {row[0] for row in bind.execute(sa.text("SELECT name FROM sqlite_master WHERE type='table'"))}
    columns = {row[1] for row in bind.execute(sa.text("PRAGMA table_info(scenarios)"))}
    if "generation_job_id" not in columns:
        op.add_column("scenarios", sa.Column("generation_job_id", sa.String(36), nullable=True, index=True))
    if "analysis_version" not in columns:
        op.add_column("scenarios", sa.Column("analysis_version", sa.Integer(), nullable=False, server_default="1"))
    if "task_plans" not in tables:
        op.create_table(
            "task_plans",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("project_id", sa.String(36), index=True),
            sa.Column("simulation_id", sa.String(36), index=True),
            sa.Column("version", sa.Integer(), default=1),
            sa.Column("status", sa.String(24), default="DRAFT"),
            sa.Column("task_count", sa.Integer(), default=0),
            sa.Column("order_count", sa.Integer(), default=0),
            sa.Column("resource_summary", sa.JSON(), default=dict),
            sa.Column("dependency_summary", sa.JSON(), default=dict),
            sa.Column("planned_metrics", sa.JSON(), default=dict),
            sa.Column("source", sa.String(32), default="auto"),
            sa.Column("created_at", sa.DateTime()),
        )


def downgrade() -> None:
    op.drop_table("task_plans")
    op.drop_column("scenarios", "generation_job_id")
    op.drop_column("scenarios", "analysis_version")
