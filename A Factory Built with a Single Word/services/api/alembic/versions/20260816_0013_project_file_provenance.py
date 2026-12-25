"""2026-08-16_0013_project_file_provenance.py — ProjectFile 溯源字段（sha256 / parse_status）

Revision ID: 20260816_0013
Revises: 20260816_0012
"""

from alembic import op
import sqlalchemy as sa


revision = "20260816_0013"
down_revision = "20260816_0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    columns = {row[1] for row in bind.execute(sa.text("PRAGMA table_info(project_files)"))}
    if "sha256" not in columns:
        op.add_column("project_files", sa.Column("sha256", sa.String(64), nullable=True, index=True))
    if "parse_status" not in columns:
        op.add_column(
            "project_files",
            sa.Column("parse_status", sa.String(24), nullable=False, server_default="unsupported"),
        )


def downgrade() -> None:
    op.drop_column("project_files", "parse_status")
    op.drop_column("project_files", "sha256")
