"""Add persistent memory, relationship, community and privacy primitives."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008_advanced_ai_platform"
down_revision: str | None = "0007_ai_provider_cost"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("anonymized_at", sa.DateTime(timezone=True), nullable=True))

    op.add_column(
        "characters",
        sa.Column(
            "owner_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "characters",
        sa.Column("visibility", sa.String(length=16), nullable=False, server_default="public"),
    )
    op.add_column(
        "characters",
        sa.Column(
            "workflow_status", sa.String(length=24), nullable=False, server_default="published"
        ),
    )
    op.add_column("characters", sa.Column("personality", sa.Text(), nullable=True))
    op.add_column("characters", sa.Column("background", sa.Text(), nullable=True))
    op.add_column("characters", sa.Column("initial_greeting", sa.Text(), nullable=True))
    op.add_column("characters", sa.Column("moderation_notes", sa.Text(), nullable=True))
    op.create_check_constraint(
        "ck_characters_visibility",
        "characters",
        "visibility IN ('private', 'unlisted', 'public')",
    )
    op.create_check_constraint(
        "ck_characters_workflow_status",
        "characters",
        "workflow_status IN ("
        "'draft', 'pending_review', 'published', 'rejected', 'suspended', 'archived'"
        ")",
    )
    op.create_index(
        "ix_characters_public_catalogue",
        "characters",
        ["published", "visibility", "workflow_status"],
    )
    op.create_index("ix_characters_owner_status", "characters", ["owner_id", "workflow_status"])

    op.create_table(
        "conversation_summaries",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("covered_message_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("covered_through_message_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("version > 0", name="ck_conversation_summary_version_positive"),
        sa.CheckConstraint(
            "covered_message_count >= 0", name="ck_conversation_summary_coverage_nonnegative"
        ),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["covered_through_message_id"], ["messages.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("conversation_id", "version", name="uq_conversation_summary_version"),
    )
    op.create_index(
        "ix_conversation_summaries_latest", "conversation_summaries", ["conversation_id", "version"]
    )

    op.create_table(
        "memories",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("character_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("source_message_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("memory_type", sa.String(length=32), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("importance", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "char_length(content) BETWEEN 1 AND 1000", name="ck_memories_content_length"
        ),
        sa.CheckConstraint("importance BETWEEN 1 AND 5", name="ck_memories_importance"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["character_id"], ["characters.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_message_id"], ["messages.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_memories_user_active", "memories", ["user_id", "active", "updated_at"])
    op.create_index(
        "ix_memories_character_active", "memories", ["user_id", "character_id", "active"]
    )

    op.create_table(
        "affinities",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("character_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("score", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_interaction_day", sa.Date(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("score BETWEEN 0 AND 100", name="ck_affinity_score"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["character_id"], ["characters.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "character_id", name="uq_affinity_user_character"),
    )
    op.create_index("ix_affinity_user_updated", "affinities", ["user_id", "updated_at"])

    op.create_table(
        "affinity_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("character_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("ai_request_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("idempotency_key", sa.String(length=180), nullable=False),
        sa.Column("delta", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("delta <> 0", name="ck_affinity_event_nonzero_delta"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["character_id"], ["characters.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["ai_request_id"], ["ai_requests.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ai_request_id"),
        sa.UniqueConstraint("idempotency_key"),
    )
    op.create_index(
        "ix_affinity_events_user_character",
        "affinity_events",
        ["user_id", "character_id", "created_at"],
    )

    op.create_table(
        "narrative_states",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("character_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("state_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("milestone", sa.String(length=64), nullable=False, server_default="beginning"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("version > 0", name="ck_narrative_version_positive"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["character_id"], ["characters.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "character_id", name="uq_narrative_user_character"),
    )

    op.create_table(
        "character_blocks",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("character_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["character_id"], ["characters.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "character_id", name="uq_character_block_user_character"),
    )

    op.create_table(
        "character_reports",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("reporter_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("character_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
        sa.Column("moderator_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("decision_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending', 'reviewed', 'dismissed')", name="ck_character_report_status"
        ),
        sa.CheckConstraint(
            "char_length(reason) BETWEEN 1 AND 1000", name="ck_character_report_reason"
        ),
        sa.ForeignKeyConstraint(["reporter_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["character_id"], ["characters.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["moderator_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("reporter_id", "character_id", name="uq_character_reporter_character"),
    )
    op.create_index(
        "ix_character_reports_status_created", "character_reports", ["status", "created_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_character_reports_status_created", table_name="character_reports")
    op.drop_table("character_reports")
    op.drop_table("character_blocks")
    op.drop_table("narrative_states")
    op.drop_index("ix_affinity_events_user_character", table_name="affinity_events")
    op.drop_table("affinity_events")
    op.drop_index("ix_affinity_user_updated", table_name="affinities")
    op.drop_table("affinities")
    op.drop_index("ix_memories_character_active", table_name="memories")
    op.drop_index("ix_memories_user_active", table_name="memories")
    op.drop_table("memories")
    op.drop_index("ix_conversation_summaries_latest", table_name="conversation_summaries")
    op.drop_table("conversation_summaries")
    op.drop_index("ix_characters_owner_status", table_name="characters")
    op.drop_index("ix_characters_public_catalogue", table_name="characters")
    op.drop_constraint("ck_characters_workflow_status", "characters", type_="check")
    op.drop_constraint("ck_characters_visibility", "characters", type_="check")
    for column in (
        "moderation_notes",
        "initial_greeting",
        "background",
        "personality",
        "workflow_status",
        "visibility",
        "owner_id",
    ):
        op.drop_column("characters", column)
    op.drop_column("users", "anonymized_at")
    op.drop_column("users", "deleted_at")
