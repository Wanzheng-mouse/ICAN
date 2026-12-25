"""2026-08-16_0016_business_events.py — 统一业务事件账本 + 订单溯源列

Revision ID: 20260816_0016
Revises: 20260816_0015
"""

from alembic import op
import sqlalchemy as sa


revision = "20260816_0016"
down_revision = "20260816_0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    tables = {row[0] for row in bind.execute(sa.text("SELECT name FROM sqlite_master WHERE type='table'"))}
    columns = {row[1] for row in bind.execute(sa.text("PRAGMA table_info(orders)"))}
    if "synthetic" not in columns:
        op.add_column("orders", sa.Column("synthetic", sa.Boolean(), nullable=False, server_default=sa.false(), index=True))
    if "source" not in columns:
        op.add_column("orders", sa.Column("source", sa.String(32), nullable=False, server_default="project", index=True))
    if "business_events" not in tables:
        op.create_table(
            "business_events",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("project_id", sa.String(36), index=True),
            sa.Column("simulation_id", sa.String(36), nullable=True, index=True),
            sa.Column("event_type", sa.String(48), index=True),
            sa.Column("entity_type", sa.String(32), index=True),
            sa.Column("entity_id", sa.String(64), index=True),
            sa.Column("payload", sa.JSON(), default=dict),
            sa.Column("occurred_at", sa.DateTime(), index=True),
        )


def downgrade() -> None:
    op.drop_table("business_events")
    op.drop_column("orders", "source")
    op.drop_column("orders", "synthetic")
