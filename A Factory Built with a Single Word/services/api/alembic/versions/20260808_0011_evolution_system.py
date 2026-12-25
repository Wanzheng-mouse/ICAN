"""add strategy_versions / evolution_experiments / evolution_candidates / evolution_snapshots / ai_analysis_records

Revision ID: 20260808_0011
Revises: 20260808_0010
"""

from alembic import op
import sqlalchemy as sa


revision = "20260808_0011"
down_revision = "20260808_0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    tables = {row[0] for row in bind.execute(sa.text("SELECT name FROM sqlite_master WHERE type='table'"))}
    if "strategy_versions" not in tables:
        op.create_table(
            "strategy_versions",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("project_id", sa.String(36), index=True),
            sa.Column("name", sa.String(120), default="策略"),
            sa.Column("version", sa.Integer(), default=1, index=True),
            sa.Column("parent_version_id", sa.String(36), nullable=True),
            sa.Column("source_evolution_id", sa.String(36), nullable=True),
            sa.Column("parameters", sa.JSON(), default=dict),
            sa.Column("status", sa.String(24), default="DRAFT"),
            sa.Column("metrics", sa.JSON(), default=dict),
            sa.Column("created_at", sa.DateTime()),
            sa.Column("activated_at", sa.DateTime(), nullable=True),
        )
    if "evolution_experiments" not in tables:
        op.create_table(
            "evolution_experiments",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("project_id", sa.String(36), index=True),
            sa.Column("scenario_id", sa.String(36), default="", index=True),
            sa.Column("baseline_run_id", sa.String(36), index=True),
            sa.Column("baseline_strategy_id", sa.String(36), nullable=True),
            sa.Column("status", sa.String(24), default="DRAFT"),
            sa.Column("optimizer", sa.String(32), default="NSGA2"),
            sa.Column("mode", sa.String(24), default="FAST"),
            sa.Column("population_size", sa.Integer(), default=8),
            sa.Column("generations", sa.Integer(), default=3),
            sa.Column("current_generation", sa.Integer(), default=0),
            sa.Column("seeds", sa.Integer(), default=1),
            sa.Column("objectives", sa.JSON(), default=list),
            sa.Column("constraints", sa.JSON(), default=list),
            sa.Column("variables", sa.JSON(), default=list),
            sa.Column("fixed_variables", sa.JSON(), default=dict),
            sa.Column("intent_text", sa.Text(), default=""),
            sa.Column("diagnosis", sa.JSON(), default=list),
            sa.Column("baseline_snapshot", sa.JSON(), default=dict),
            sa.Column("ai_summary", sa.Text(), default=""),
            sa.Column("created_at", sa.DateTime()),
            sa.Column("started_at", sa.DateTime(), nullable=True),
            sa.Column("completed_at", sa.DateTime(), nullable=True),
        )
    if "evolution_candidates" not in tables:
        op.create_table(
            "evolution_candidates",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("experiment_id", sa.String(36), index=True),
            sa.Column("generation", sa.Integer(), default=1),
            sa.Column("parameters", sa.JSON(), default=dict),
            sa.Column("status", sa.String(24), default="CREATED"),
            sa.Column("run_id", sa.String(36), nullable=True),
            sa.Column("metrics", sa.JSON(), default=dict),
            sa.Column("fitness", sa.JSON(), default=dict),
            sa.Column("constraint_violations", sa.JSON(), default=list),
            sa.Column("pareto_rank", sa.Integer(), nullable=True),
            sa.Column("crowding_distance", sa.Float(), nullable=True),
            sa.Column("reason", sa.Text(), default=""),
            sa.Column("created_at", sa.DateTime()),
            sa.Column("updated_at", sa.DateTime()),
        )
    if "evolution_snapshots" not in tables:
        op.create_table(
            "evolution_snapshots",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("experiment_id", sa.String(36), index=True),
            sa.Column("run_id", sa.String(36), index=True),
            sa.Column("kind", sa.String(24), default="baseline"),
            sa.Column("simulation_time", sa.Float(), default=0.0),
            sa.Column("metrics", sa.JSON(), default=dict),
            sa.Column("agent_metrics", sa.JSON(), default=dict),
            sa.Column("created_at", sa.DateTime()),
        )
    if "ai_analysis_records" not in tables:
        op.create_table(
            "ai_analysis_records",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("experiment_id", sa.String(36), index=True),
            sa.Column("kind", sa.String(24), default="diagnose"),
            sa.Column("provider", sa.String(24), default="rule"),
            sa.Column("input_summary", sa.JSON(), default=dict),
            sa.Column("output", sa.JSON(), default=dict),
            sa.Column("created_at", sa.DateTime()),
        )


def downgrade() -> None:
    op.drop_table("ai_analysis_records")
    op.drop_table("evolution_snapshots")
    op.drop_table("evolution_candidates")
    op.drop_table("evolution_experiments")
    op.drop_table("strategy_versions")
