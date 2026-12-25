"""2026-08-16_0018_requirement_and_ai_invocations.py — Requirement 域 + AI 调用审计

Revision ID: 20260816_0018
Revises: 20260816_0017
"""

from alembic import op
import sqlalchemy as sa


revision = "20260816_0018"
down_revision = "20260816_0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    tables = {row[0] for row in bind.execute(sa.text("SELECT name FROM sqlite_master WHERE type='table'"))}

    if "requirement_versions" not in tables:
        op.create_table(
            "requirement_versions",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("project_id", sa.String(36), index=True),
            sa.Column("version", sa.Integer(), index=True),
            sa.Column("generation_job_id", sa.String(36), nullable=True, index=True),
            sa.Column("requirement_text", sa.Text()),
            sa.Column("profile", sa.JSON(), default=dict),
            sa.Column("assumptions", sa.JSON(), default=list),
            sa.Column("questions", sa.JSON(), default=list),
            sa.Column("risks", sa.JSON(), default=list),
            sa.Column("confidence", sa.Integer(), default=0),
            sa.Column("analysis_method", sa.String(48), default="deterministic_fallback"),
            sa.Column("candidate_guidance", sa.JSON(), default=list),
            sa.Column("sources", sa.JSON(), default=list),
            sa.Column("parent_version_id", sa.String(36), nullable=True),
            sa.Column("change_summary", sa.String(255), default=""),
            sa.Column("status", sa.String(24), default="ACTIVE", index=True),
            sa.Column("created_at", sa.DateTime()),
            sa.Column("updated_at", sa.DateTime()),
            sa.Column("approved_at", sa.DateTime(), nullable=True),
            sa.UniqueConstraint("project_id", "version", name="uq_requirement_version"),
        )
    if "requirement_conflicts" not in tables:
        op.create_table(
            "requirement_conflicts",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("requirement_version_id", sa.String(36), index=True),
            sa.Column("project_id", sa.String(36), index=True),
            sa.Column("conflict_type", sa.String(48), index=True),
            sa.Column("field_a", sa.String(64)),
            sa.Column("field_b", sa.String(64)),
            sa.Column("value_a", sa.Text()),
            sa.Column("value_b", sa.Text()),
            sa.Column("description", sa.Text()),
            sa.Column("severity", sa.String(16), default="warning"),
            sa.Column("resolved", sa.Boolean(), default=False, index=True),
            sa.Column("resolution", sa.String(24), nullable=True),
            sa.Column("resolved_value", sa.Text(), nullable=True),
            sa.Column("resolved_by", sa.String(36), nullable=True),
            sa.Column("created_at", sa.DateTime()),
            sa.Column("resolved_at", sa.DateTime(), nullable=True),
        )
    if "requirement_source_refs" not in tables:
        op.create_table(
            "requirement_source_refs",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("requirement_version_id", sa.String(36), index=True),
            sa.Column("file_id", sa.String(36), index=True),
            sa.Column("project_id", sa.String(36), index=True),
            sa.Column("created_at", sa.DateTime()),
        )
    if "domain_transition_rules" not in tables:
        op.create_table(
            "domain_transition_rules",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("entity_type", sa.String(32), index=True),
            sa.Column("from_state", sa.String(48)),
            sa.Column("to_state", sa.String(48)),
            sa.Column("allowed", sa.Boolean(), default=True),
            sa.Column("conditions", sa.JSON(), default=dict),
            sa.Column("created_at", sa.DateTime()),
            sa.UniqueConstraint("entity_type", "from_state", "to_state", name="uq_transition_rule"),
        )
    if "transition_audit_logs" not in tables:
        op.create_table(
            "transition_audit_logs",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("entity_type", sa.String(32), index=True),
            sa.Column("entity_id", sa.String(64), index=True),
            sa.Column("from_state", sa.String(48)),
            sa.Column("to_state", sa.String(48)),
            sa.Column("decision", sa.String(16)),
            sa.Column("reason", sa.String(64)),
            sa.Column("message", sa.String(255), default=""),
            sa.Column("user_id", sa.String(36), nullable=True),
            sa.Column("run_id", sa.String(36), nullable=True),
            sa.Column("correlation_id", sa.String(36), nullable=True),
            sa.Column("created_at", sa.DateTime(), index=True),
        )
    if "ai_invocations" not in tables:
        op.create_table(
            "ai_invocations",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("kind", sa.String(32), index=True),
            sa.Column("provider", sa.String(24), default="rule"),
            sa.Column("model", sa.String(64), default=""),
            sa.Column("prompt_version", sa.String(48), default=""),
            sa.Column("request_hash", sa.String(32), default="", index=True),
            sa.Column("response_hash", sa.String(32), default=""),
            sa.Column("latency_ms", sa.Integer(), default=0),
            sa.Column("tokens", sa.JSON(), default=dict),
            sa.Column("fallback_reason", sa.String(255), nullable=True),
            sa.Column("schema_valid", sa.Boolean(), default=False),
            sa.Column("project_id", sa.String(36), nullable=True, index=True),
            sa.Column("run_id", sa.String(36), nullable=True, index=True),
            sa.Column("correlation_id", sa.String(36), nullable=True, index=True),
            sa.Column("created_at", sa.DateTime()),
        )


def downgrade() -> None:
    op.drop_table("requirement_source_refs")
    op.drop_table("ai_invocations")
    op.drop_table("transition_audit_logs")
    op.drop_table("domain_transition_rules")
    op.drop_table("requirement_conflicts")
    op.drop_table("requirement_versions")
