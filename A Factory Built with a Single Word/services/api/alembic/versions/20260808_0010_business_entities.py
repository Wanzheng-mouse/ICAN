"""add orders / order_items / alerts business entities

Revision ID: 20260808_0010
Revises: 20260807_0009
"""

from alembic import op
import sqlalchemy as sa


revision = "20260808_0010"
down_revision = "20260807_0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    tables = {row[0] for row in bind.execute(sa.text("SELECT name FROM sqlite_master WHERE type='table'"))}
    if "orders" not in tables:
        op.create_table(
            "orders",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("project_id", sa.String(36), index=True),
            sa.Column("scene_id", sa.String(36), nullable=True, index=True),
            sa.Column("order_no", sa.String(64), index=True),
            sa.Column("type", sa.String(24), default="outbound"),
            sa.Column("priority", sa.Integer(), default=3),
            sa.Column("status", sa.String(24), default="CREATED", index=True),
            sa.Column("current_stage", sa.String(48), default="CREATED"),
            sa.Column("sku", sa.String(64), default=""),
            sa.Column("quantity", sa.Integer(), default=1),
            sa.Column("package_type", sa.String(32), default="tote"),
            sa.Column("weight", sa.Float(), default=0.0),
            sa.Column("source_location", sa.String(64), default="storage"),
            sa.Column("destination", sa.String(64), default="outbound"),
            sa.Column("deadline", sa.DateTime(), nullable=True),
            sa.Column("created_at", sa.DateTime(), index=True),
            sa.Column("updated_at", sa.DateTime()),
            sa.Column("completed_at", sa.DateTime(), nullable=True),
            sa.Column("deleted_at", sa.DateTime(), nullable=True, index=True),
            sa.Column("reserved_quantity", sa.Integer(), default=0),
        )
    if "order_items" not in tables:
        op.create_table(
            "order_items",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("order_id", sa.String(36), index=True),
            sa.Column("project_id", sa.String(36), index=True),
            sa.Column("sku", sa.String(64), index=True),
            sa.Column("quantity", sa.Integer(), default=1),
            sa.Column("weight", sa.Float(), default=0.0),
            sa.Column("package_type", sa.String(32), default="tote"),
            sa.Column("source_location", sa.String(64), default="storage"),
            sa.Column("destination", sa.String(64), default="outbound"),
            sa.Column("reserved_quantity", sa.Integer(), default=0),
        )
    if "alerts" not in tables:
        op.create_table(
            "alerts",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("project_id", sa.String(36), index=True),
            sa.Column("run_id", sa.String(36), nullable=True, index=True),
            sa.Column("alert_type", sa.String(48), index=True),
            sa.Column("level", sa.String(16), default="warning", index=True),
            sa.Column("status", sa.String(16), default="OPEN", index=True),
            sa.Column("source_type", sa.String(32), default="simulation"),
            sa.Column("source_id", sa.String(64), nullable=True, index=True),
            sa.Column("message", sa.Text(), default=""),
            sa.Column("payload", sa.JSON(), default=dict),
            sa.Column("created_at", sa.DateTime(), index=True),
            sa.Column("updated_at", sa.DateTime()),
            sa.Column("resolved_at", sa.DateTime(), nullable=True),
        )


def downgrade() -> None:
    op.drop_table("alerts")
    op.drop_table("order_items")
    op.drop_table("orders")
