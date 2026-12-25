"""2026-08-16_0015_scenario_navigation.py — Scenario 路网与物理单位元数据

Revision ID: 20260816_0015
Revises: 20260816_0014
"""

from alembic import op
import sqlalchemy as sa


revision = "20260816_0015"
down_revision = "20260816_0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    columns = {row[1] for row in bind.execute(sa.text("PRAGMA table_info(scenarios)"))}
    if "navigation_graph" not in columns:
        op.add_column("scenarios", sa.Column("navigation_graph", sa.JSON(), nullable=True))
    if "physical_units" not in columns:
        op.add_column("scenarios", sa.Column("physical_units", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("scenarios", "physical_units")
    op.drop_column("scenarios", "navigation_graph")
