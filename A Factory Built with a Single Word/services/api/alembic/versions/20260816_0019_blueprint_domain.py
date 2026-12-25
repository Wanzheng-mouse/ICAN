"""2026-08-16_0019_blueprint_domain.py — WarehouseBlueprintVersion + SceneModelCache

Revision ID: 20260816_0019
Revises: 20260816_0018
"""

from alembic import op
import sqlalchemy as sa


revision = "20260816_0019"
down_revision = "20260816_0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    tables = {row[0] for row in bind.execute(sa.text("SELECT name FROM sqlite_master WHERE type='table'"))}
    # Scenario 蓝图溯源列
    scenario_columns = {row[1] for row in bind.execute(sa.text("PRAGMA table_info(scenarios)"))}
    if "blueprint_version_id" not in scenario_columns:
        op.add_column("scenarios", sa.Column("blueprint_version_id", sa.String(36), nullable=True, index=True))
    if "blueprint_hash" not in scenario_columns:
        op.add_column("scenarios", sa.Column("blueprint_hash", sa.String(32), nullable=True, index=True))
    if "warehouse_blueprint_versions" not in tables:
        op.create_table(
            "warehouse_blueprint_versions",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("project_id", sa.String(36), index=True),
            sa.Column("requirement_version_id", sa.String(36), index=True),
            sa.Column("version", sa.Integer(), index=True),
            sa.Column("status", sa.String(24), default="DRAFT", index=True),
            sa.Column("schema_version", sa.String(16), default="1.0"),
            sa.Column("blueprint", sa.JSON(), default=dict),
            sa.Column("blueprint_hash", sa.String(32), default="", index=True),
            sa.Column("validation", sa.JSON(), default=dict),
            sa.Column("parent_version_id", sa.String(36), nullable=True),
            sa.Column("source", sa.String(24), default="ai"),
            sa.Column("created_by", sa.String(36), nullable=True),
            sa.Column("created_at", sa.DateTime()),
            sa.Column("approved_at", sa.DateTime(), nullable=True),
        )
    if "scene_model_cache" not in tables:
        op.create_table(
            "scene_model_cache",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("project_id", sa.String(36), index=True),
            sa.Column("blueprint_version_id", sa.String(36), index=True),
            sa.Column("blueprint_hash", sa.String(32), index=True),
            sa.Column("scene_model", sa.JSON(), default=dict),
            sa.Column("scene_hash", sa.String(32), default="", index=True),
            sa.Column("created_at", sa.DateTime()),
        )


def downgrade() -> None:
    op.drop_table("scene_model_cache")
    op.drop_table("warehouse_blueprint_versions")
