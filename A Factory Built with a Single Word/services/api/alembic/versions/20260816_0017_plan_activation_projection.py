"""2026-08-16_0017_plan_activation_projection.py — 第三轮审查补强

Revision ID: 20260816_0017
Revises: 20260816_0016
"""

from alembic import op
import sqlalchemy as sa


revision = "20260816_0017"
down_revision = "20260816_0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    tables = {row[0] for row in bind.execute(sa.text("SELECT name FROM sqlite_master WHERE type='table'"))}

    # business_events：幂等/链路字段
    columns = {row[1] for row in bind.execute(sa.text("PRAGMA table_info(business_events)"))}
    if "sequence" not in columns:
        op.add_column("business_events", sa.Column("sequence", sa.Integer(), nullable=False, server_default="0", index=True))
    if "idempotency_key" not in columns:
        op.add_column("business_events", sa.Column("idempotency_key", sa.String(96), nullable=False, server_default=""))
    if "causation_id" not in columns:
        op.add_column("business_events", sa.Column("causation_id", sa.String(36), nullable=True))
    if "correlation_id" not in columns:
        op.add_column("business_events", sa.Column("correlation_id", sa.String(36), nullable=True, index=True))
    if "schema_version" not in columns:
        op.add_column("business_events", sa.Column("schema_version", sa.Integer(), nullable=False, server_default="1"))
    # SQLite 无法 ALTER 加约束 → 唯一索引实现幂等（P0-9）
    indexes = {row[1] for row in bind.execute(sa.text("PRAGMA index_list(business_events)"))}
    if "uq_business_event_idempotent" not in indexes:
        op.create_index(
            "uq_business_event_idempotent",
            "business_events",
            ["simulation_id", "event_type", "entity_id"],
            unique=True,
        )

    # task_plan_versions：版本依赖 + 唯一约束 + stale
    tp_columns = {row[1] for row in bind.execute(sa.text("PRAGMA table_info(task_plan_versions)"))}
    for name, column in (
        ("requirement_version_id", sa.Column("requirement_version_id", sa.String(64), nullable=True, index=True)),
        ("analysis_version_id", sa.Column("analysis_version_id", sa.String(64), nullable=True, index=True)),
        ("scene_version_id", sa.Column("scene_version_id", sa.String(64), nullable=True, index=True)),
        ("graph_version_id", sa.Column("graph_version_id", sa.String(64), nullable=True, index=True)),
        ("order_set_hash", sa.Column("order_set_hash", sa.String(32), nullable=True, index=True)),
        ("revision", sa.Column("revision", sa.Integer(), nullable=False, server_default="1")),
        ("stale", sa.Column("stale", sa.Boolean(), nullable=False, server_default=sa.false(), index=True)),
    ):
        if name not in tp_columns:
            op.add_column("task_plan_versions", column)

    # task_plans：乐观锁 revision
    plan_columns = {row[1] for row in bind.execute(sa.text("PRAGMA table_info(task_plans)"))}
    if "revision" not in plan_columns:
        op.add_column("task_plans", sa.Column("revision", sa.Integer(), nullable=False, server_default="1"))

    # project_files：软删除
    pf_columns = {row[1] for row in bind.execute(sa.text("PRAGMA table_info(project_files)"))}
    if "deleted_at" not in pf_columns:
        op.add_column("project_files", sa.Column("deleted_at", sa.DateTime(), nullable=True, index=True))

    # 新表：PlanActivation + MetricProjection
    if "plan_activations" not in tables:
        op.create_table(
            "plan_activations",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("plan_id", sa.String(36), index=True),
            sa.Column("simulation_id", sa.String(36), index=True),
            sa.Column("from_version", sa.Integer(), default=1),
            sa.Column("to_version", sa.Integer(), default=1),
            sa.Column("status", sa.String(32), default="CUTOVER_COMPLETE"),
            sa.Column("note", sa.String(255), default=""),
            sa.Column("created_at", sa.DateTime()),
        )
    if "metric_projections" not in tables:
        op.create_table(
            "metric_projections",
            sa.Column("simulation_id", sa.String(36), primary_key=True),
            sa.Column("project_id", sa.String(36), index=True),
            sa.Column("orders_completed", sa.Integer(), default=0),
            sa.Column("orders_total", sa.Integer(), default=0),
            sa.Column("stock_moved_count", sa.Integer(), default=0),
            sa.Column("tasks_completed", sa.Integer(), default=0),
            sa.Column("events_consumed", sa.Integer(), default=0),
            sa.Column("source", sa.String(24), default="business_events"),
            sa.Column("updated_at", sa.DateTime()),
        )


def downgrade() -> None:
    op.drop_table("metric_projections")
    op.drop_table("plan_activations")
    op.drop_column("project_files", "deleted_at")
    op.drop_column("task_plans", "revision")
    op.drop_column("task_plan_versions", "stale")
    op.drop_column("task_plan_versions", "revision")
    op.drop_column("task_plan_versions", "order_set_hash")
    op.drop_column("task_plan_versions", "graph_version_id")
    op.drop_column("task_plan_versions", "scene_version_id")
    op.drop_column("task_plan_versions", "analysis_version_id")
    op.drop_column("task_plan_versions", "requirement_version_id")
    op.drop_column("business_events", "schema_version")
    op.drop_column("business_events", "correlation_id")
    op.drop_column("business_events", "causation_id")
    op.drop_column("business_events", "idempotency_key")
    op.drop_column("business_events", "sequence")
