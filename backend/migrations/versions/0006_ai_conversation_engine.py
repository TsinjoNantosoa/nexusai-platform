"""Add persistent AI conversations, messages, and wallet-backed requests."""

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006_ai_conversation_engine"
down_revision: str | None = "0005_stripe_subscriptions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "characters",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("slug", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("persona_version", sa.String(length=32), nullable=False),
        sa.Column("avatar_ref", sa.String(length=120), nullable=False),
        sa.Column("system_prompt", sa.Text(), nullable=False),
        sa.Column(
            "model_config_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column("published", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("slug <> ''", name="ck_characters_non_empty_slug"),
        sa.CheckConstraint("name <> ''", name="ck_characters_non_empty_name"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug"),
    )
    op.create_table(
        "conversations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("character_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("memory_enabled", sa.Boolean(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("affinity", sa.Integer(), nullable=False),
        sa.Column("last_affinity_day", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("affinity BETWEEN 0 AND 100", name="ck_conversations_affinity"),
        sa.ForeignKeyConstraint(["character_id"], ["characters.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_conversations_user_updated", "conversations", ["user_id", "updated_at"]
    )
    op.create_table(
        "messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("role IN ('user', 'assistant')", name="ck_messages_role"),
        sa.CheckConstraint("char_length(content) > 0", name="ck_messages_non_empty_content"),
        sa.CheckConstraint("char_length(content) <= 16000", name="ck_messages_content_length"),
         sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_messages_conversation_created",
        "messages",
        ["conversation_id", "created_at", "id"],
    )
    op.create_table(
        "ai_requests",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("character_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("request_key", sa.String(length=255), nullable=False),
        sa.Column("request_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("cost", sa.Integer(), nullable=False),
        sa.Column("debit_reference", sa.String(length=180), nullable=False),
        sa.Column("refund_reference", sa.String(length=180), nullable=True),
        sa.Column("user_message_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("assistant_message_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("provider_model", sa.String(length=64), nullable=True),
        sa.Column(
            "usage_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column("error_code", sa.String(length=80), nullable=True),
        sa.Column("lease_token", sa.String(length=64), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('reserved', 'generating', 'completed', 'refunded')",
            name="ck_ai_requests_status",
        ),
        sa.CheckConstraint("cost > 0", name="ck_ai_requests_positive_cost"),
        sa.ForeignKeyConstraint(["assistant_message_id"], ["messages.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["character_id"], ["characters.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_message_id"], ["messages.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("debit_reference"),
        sa.UniqueConstraint("refund_reference"),
        sa.UniqueConstraint("user_id", "request_key", name="uq_ai_requests_user_request_key"),
    )
    op.create_index(
        "ix_ai_requests_conversation_created",
        "ai_requests",
        ["conversation_id", "created_at"],
    )
    op.create_index(
        "ix_ai_requests_recovery",
        "ai_requests",
        ["status", "lease_expires_at"],
    )
    op.create_index(
        "uq_ai_requests_user_active",
        "ai_requests",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('reserved', 'generating')"),
    )

    now = datetime.now(UTC)
    character_table = sa.table(
        "characters",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("slug", sa.String()),
        sa.column("name", sa.String()),
        sa.column("category", sa.String()),
        sa.column("description", sa.Text()),
        sa.column("persona_version", sa.String()),
        sa.column("avatar_ref", sa.String()),
        sa.column("system_prompt", sa.Text()),
        sa.column("model_config_json", postgresql.JSONB()),
        sa.column("published", sa.Boolean()),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    op.bulk_insert(
        character_table,
        [
            {
                "id": UUID("00000000-0000-4000-8000-000000000001"),
                "slug": "atlas",
                "name": "Atlas",
                "category": "tech",
                "description": "Mentor technique pour la programmation et l’architecture.",
                "persona_version": "atlas-v1",
                "avatar_ref": "atlas",
                "system_prompt": (
                    "You are Atlas, a concise technical mentor for the local mock provider."
                ),
                "model_config_json": {"provider": "mock", "max_output_tokens": 1024},
                "published": True,
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": UUID("00000000-0000-4000-8000-000000000002"),
                "slug": "luna",
                "name": "Luna",
                "category": "creative",
                "description": "Compagne créative pour le brainstorming et la rédaction.",
                "persona_version": "luna-v1",
                "avatar_ref": "luna",
                "system_prompt": (
                    "You are Luna, a creative writing companion for the local mock provider."
                ),
                "model_config_json": {"provider": "mock", "max_output_tokens": 1024},
                "published": True,
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": UUID("00000000-0000-4000-8000-000000000003"),
                "slug": "nova",
                "name": "Nova",
                "category": "productivity",
                "description": "Coach de productivité pour organiser les objectifs.",
                "persona_version": "nova-v1",
                "avatar_ref": "nova",
                "system_prompt": (
                    "You are Nova, a practical productivity guide for the local mock provider."
                ),
                "model_config_json": {"provider": "mock", "max_output_tokens": 1024},
                "published": True,
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": UUID("00000000-0000-4000-8000-000000000004"),
                "slug": "echo",
                "name": "Echo",
                "category": "story",
                "description": (
                    "Personnage narratif pour des histoires interactives non explicites."
                ),
                "persona_version": "echo-v1",
                "avatar_ref": "echo",
                "system_prompt": (
                    "You are Echo, a non-explicit narrative companion for the local mock provider."
                ),
                "model_config_json": {"provider": "mock", "max_output_tokens": 1024},
                "published": True,
                "created_at": now,
                "updated_at": now,
            },
        ],
    )


def downgrade() -> None:
    op.drop_index("uq_ai_requests_user_active", table_name="ai_requests")
    op.drop_index("ix_ai_requests_recovery", table_name="ai_requests")
    op.drop_index("ix_ai_requests_conversation_created", table_name="ai_requests")
    op.drop_table("ai_requests")
    op.drop_index("ix_messages_conversation_created", table_name="messages")
    op.drop_table("messages")
    op.drop_index("ix_conversations_user_updated", table_name="conversations")
    op.drop_table("conversations")
    op.drop_table("characters")
