"""2026-08-18_0020_event_layers.py — 事件分层（AUDIT/DOMAIN/TELEMETRY）

Revision ID: 20260818_0020
Revises: 20260816_0019
"""

from alembic import op
import sqlalchemy as sa


revision = "20260818_0020"
down_revision = "20260816_0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    columns = {row[1] for row in bind.execute(sa.text("PRAGMA table_info(business_events)"))}
    if "event_layer" not in columns:
        op.add_column(
            "business_events",
            sa.Column("event_layer", sa.String(24), nullable=False, server_default="DOMAIN_EVENT", index=True),
        )


def downgrade() -> None:
    op.drop_column("business_events", "event_layer")
