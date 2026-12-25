"""2026-08-16_0014_task_plan_formal.py — TaskPlan 正式化（版本明细实体）

Revision ID: 20260816_0014
Revises: 20260816_0013
"""

from alembic import op
import sqlalchemy as sa


revision = "20260816_0014"
down_revision = "20260816_0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    tables = {row[0] for row in bind.execute(sa.text("SELECT name FROM sqlite_master WHERE type='table'"))}
    columns = {row[1] for row in bind.execute(sa.text("PRAGMA table_info(task_plans)"))}
    if "current_version" not in columns:
        op.add_column("task_plans", sa.Column("current_version", sa.Integer(), nullable=False, server_default="1"))
    if "task_plan_versions" not in tables:
        op.create_table(
            "task_plan_versions",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("plan_id", sa.String(36), index=True),
            sa.Column("project_id", sa.String(36), index=True),
            sa.Column("simulation_id", sa.String(36), index=True),
            sa.Column("version", sa.Integer(), default=1),
            sa.Column("tasks", sa.JSON(), default=list),
            sa.Column("validation", sa.JSON(), default=dict),
            sa.Column("explanations", sa.JSON(), default=list),
            sa.Column("change_summary", sa.String(255), default=""),
            sa.Column("source", sa.String(32), default="auto"),
            sa.Column("created_at", sa.DateTime()),
        )


def downgrade() -> None:
    op.drop_table("task_plan_versions")
    op.drop_column("task_plans", "current_version")
