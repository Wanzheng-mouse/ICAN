"""add projects.active_scene_id

Revision ID: 20260807_0009
Revises: 20260721_0008
"""

from alembic import op
import sqlalchemy as sa


revision = "20260807_0009"
down_revision = "20260721_0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    columns = {row[1] for row in bind.execute(sa.text("PRAGMA table_info(projects)"))}
    if "active_scene_id" not in columns:
        op.add_column("projects", sa.Column("active_scene_id", sa.String(36), nullable=True))
    projects = sa.table("projects", sa.column("id", sa.String), sa.column("active_scene_id", sa.String))
    scenarios = sa.table("scenarios", sa.column("project_id", sa.String), sa.column("id", sa.String), sa.column("updated_at", sa.DateTime))
    latest = (
        bind.execute(
            sa.select(scenarios.c.project_id, scenarios.c.id)
            .order_by(scenarios.c.project_id, scenarios.c.updated_at.desc())
        ).fetchall()
    )
    by_project: dict[str, str] = {}
    for project_id, scene_id in latest:
        by_project.setdefault(project_id, scene_id)
    for project_id, scene_id in by_project.items():
        bind.execute(projects.update().where(projects.c.id == project_id).values(active_scene_id=scene_id))


def downgrade() -> None:
    op.drop_column("projects", "active_scene_id")
