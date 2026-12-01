"""Add durable Premium subscription state and invoice fulfillment records."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005_stripe_subscriptions"
down_revision: str | None = "0004_stripe_webhook_inbox"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "stripe_webhook_events",
        sa.Column("stripe_event_created_at", sa.Integer(), nullable=True),
    )
    op.create_table(
        "user_subscriptions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("stripe_account_id", sa.String(length=64), nullable=False),
        sa.Column("stripe_customer_id", sa.String(length=120), nullable=False),
        sa.Column("stripe_subscription_id", sa.String(length=120), nullable=False),
        sa.Column("stripe_item_id", sa.String(length=120), nullable=False),
        sa.Column("stripe_product_id", sa.String(length=120), nullable=False),
        sa.Column("stripe_price_id", sa.String(length=120), nullable=False),
        sa.Column("checkout_session_id", sa.String(length=120), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("current_period_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("current_period_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("paid_through_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancel_at_period_end", sa.Boolean(), nullable=False),
        sa.Column("cancel_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancellation_idempotency_key", sa.String(length=255), nullable=True),
        sa.Column("last_event_created_at", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('incomplete', 'incomplete_expired', 'trialing', 'active', "
            "'past_due', 'unpaid', 'paused', 'canceled')",
            name="ck_user_subscription_status",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "stripe_account_id",
            "stripe_subscription_id",
            name="uq_user_subscription_account_subscription",
        ),
        sa.UniqueConstraint(
            "stripe_account_id",
            "stripe_customer_id",
            "stripe_subscription_id",
            name="uq_user_subscription_account_customer_subscription",
        ),
    )
    op.create_index(
        "ix_user_subscription_user_updated",
        "user_subscriptions",
        ["user_id", "updated_at"],
    )
    op.create_index(
        "uq_user_subscription_user_account_active",
        "user_subscriptions",
        ["user_id", "stripe_account_id"],
        unique=True,
        postgresql_where=sa.text(
            "status IN ('incomplete', 'trialing', 'active', 'past_due', 'unpaid', 'paused')"
        ),
    )
    op.create_table(
        "subscription_checkout_attempts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("stripe_account_id", sa.String(length=64), nullable=False),
        sa.Column("stripe_customer_id", sa.String(length=120), nullable=False),
        sa.Column("stripe_product_id", sa.String(length=120), nullable=False),
        sa.Column("stripe_price_id", sa.String(length=120), nullable=False),
        sa.Column("checkout_session_id", sa.String(length=120), nullable=True),
        sa.Column("stripe_subscription_id", sa.String(length=120), nullable=True),
        sa.Column("idempotency_key", sa.String(length=255), nullable=False),
        sa.Column("request_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("session_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending', 'creating', 'created', 'unknown', 'expired', 'completed')",
            name="ck_subscription_attempt_status",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key"),
        sa.UniqueConstraint(
            "stripe_account_id",
            "checkout_session_id",
            name="uq_subscription_attempt_account_session",
        ),
        sa.UniqueConstraint(
            "stripe_account_id",
            "stripe_subscription_id",
            name="uq_subscription_attempt_account_subscription",
        ),
    )
    op.create_index(
        "uq_subscription_attempt_user_account_active",
        "subscription_checkout_attempts",
        ["user_id", "stripe_account_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('pending', 'creating', 'created', 'unknown')"),
    )
    op.create_index(
        "ix_subscription_attempt_account_session",
        "subscription_checkout_attempts",
        ["stripe_account_id", "checkout_session_id"],
    )
    op.create_table(
        "subscription_invoice_fulfillments",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("subscription_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("stripe_account_id", sa.String(length=64), nullable=False),
        sa.Column("stripe_invoice_id", sa.String(length=120), nullable=False),
        sa.Column("stripe_subscription_id", sa.String(length=120), nullable=False),
        sa.Column("stripe_payment_intent_id", sa.String(length=120), nullable=True),
        sa.Column("stripe_invoice_payment_id", sa.String(length=120), nullable=True),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("amount_cents", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("gems", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("stripe_event_id", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount_cents > 0", name="ck_subscription_invoice_positive_amount"),
        sa.CheckConstraint("gems > 0", name="ck_subscription_invoice_positive_gems"),
        sa.CheckConstraint(
            "status IN ('processing', 'fulfilled', 'review', 'failed')",
            name="ck_subscription_invoice_status",
        ),
        sa.ForeignKeyConstraint(["subscription_id"], ["user_subscriptions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "stripe_account_id",
            "stripe_invoice_id",
            name="uq_subscription_invoice_account_invoice",
        ),
        sa.UniqueConstraint(
            "stripe_account_id",
            "stripe_subscription_id",
            "period_start",
            "period_end",
            name="uq_subscription_invoice_account_period",
        ),
        sa.UniqueConstraint(
            "stripe_account_id",
            "stripe_payment_intent_id",
            name="uq_subscription_invoice_account_payment_intent",
        ),
    )
    op.create_index(
        "ix_subscription_invoice_user_created",
        "subscription_invoice_fulfillments",
        ["user_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_subscription_invoice_user_created", table_name="subscription_invoice_fulfillments"
    )
    op.drop_table("subscription_invoice_fulfillments")
    op.drop_index(
        "ix_subscription_attempt_account_session", table_name="subscription_checkout_attempts"
    )
    op.drop_index(
        "uq_subscription_attempt_user_account_active", table_name="subscription_checkout_attempts"
    )
    op.drop_table("subscription_checkout_attempts")
    op.drop_index("uq_user_subscription_user_account_active", table_name="user_subscriptions")
    op.drop_index("ix_user_subscription_user_updated", table_name="user_subscriptions")
    op.drop_table("user_subscriptions")
    op.drop_column("stripe_webhook_events", "stripe_event_created_at")
