from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    email: Mapped[str] = mapped_column(String(320), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="user")
    age_confirmed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    terms_accepted: Mapped[bool] = mapped_column(Boolean, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    anonymized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    wallet: Mapped["Wallet"] = relationship(back_populates="user", uselist=False)
    sessions: Mapped[list["SessionModel"]] = relationship(back_populates="user")

    __table_args__ = (
        CheckConstraint("role IN ('user', 'admin')", name="ck_users_role"),
        Index("ix_users_email", "email"),
    )


class SessionModel(Base):
    __tablename__ = "sessions"

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    csrf_token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    user: Mapped[User] = relationship(back_populates="sessions")

    __table_args__ = (Index("ix_sessions_user_active", "user_id", "revoked_at", "expires_at"),)


class Wallet(Base):
    __tablename__ = "wallets"

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    balance: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    user: Mapped[User] = relationship(back_populates="wallet")
    entries: Mapped[list["WalletEntry"]] = relationship(back_populates="wallet")

    __table_args__ = (CheckConstraint("balance >= 0", name="ck_wallets_non_negative_balance"),)


class WalletEntry(Base):
    __tablename__ = "wallet_entries"

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    wallet_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("wallets.id", ondelete="CASCADE"), nullable=False
    )
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    entry_type: Mapped[str] = mapped_column(String(32), nullable=False)
    reference: Mapped[str] = mapped_column(String(180), nullable=False, unique=True)
    original_reference: Mapped[str | None] = mapped_column(String(180))
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    wallet: Mapped[Wallet] = relationship(back_populates="entries")

    __table_args__ = (
        CheckConstraint("amount <> 0", name="ck_wallet_entries_non_zero_amount"),
        Index("ix_wallet_entries_wallet_created", "wallet_id", "created_at"),
    )


class Product(Base):
    __tablename__ = "products"

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    sku: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    product_type: Mapped[str] = mapped_column(String(16), nullable=False)
    price_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="EUR")
    gems: Mapped[int] = mapped_column(Integer, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    stripe_product_id: Mapped[str | None] = mapped_column(String(120))
    stripe_price_id: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    __table_args__ = (
        CheckConstraint("price_cents >= 0", name="ck_products_non_negative_price"),
        CheckConstraint("gems >= 0", name="ck_products_non_negative_gems"),
        CheckConstraint(
            "product_type IN ('free', 'one_time', 'recurring')", name="ck_products_type"
        ),
    )


class StripeCatalogueMapping(Base):
    __tablename__ = "stripe_catalogue_mappings"

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    product_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), nullable=False
    )
    stripe_account_id: Mapped[str] = mapped_column(String(64), nullable=False)
    stripe_product_id: Mapped[str] = mapped_column(String(120), nullable=False)
    stripe_price_id: Mapped[str] = mapped_column(String(120), nullable=False)
    catalogue_version: Mapped[str] = mapped_column(String(64), nullable=False)
    synchronized_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    product: Mapped[Product] = relationship()

    __table_args__ = (
        UniqueConstraint(
            "product_id",
            "stripe_account_id",
            "catalogue_version",
            name="uq_stripe_mapping_product_account_version",
        ),
        UniqueConstraint(
            "stripe_account_id",
            "stripe_product_id",
            "catalogue_version",
            name="uq_stripe_mapping_product_account_resource",
        ),
        UniqueConstraint(
            "stripe_account_id",
            "stripe_price_id",
            "catalogue_version",
            name="uq_stripe_mapping_price_account_resource",
        ),
        Index("ix_stripe_mapping_account_product", "stripe_account_id", "product_id"),
    )


class StripeCustomerMapping(Base):
    __tablename__ = "stripe_customer_mappings"

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    stripe_account_id: Mapped[str] = mapped_column(String(64), nullable=False)
    stripe_customer_id: Mapped[str | None] = mapped_column(String(120))
    creation_status: Mapped[str] = mapped_column(String(16), nullable=False, default="creating")
    creation_idempotency_key: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    __table_args__ = (
        UniqueConstraint("user_id", "stripe_account_id", name="uq_stripe_customer_user_account"),
        UniqueConstraint(
            "stripe_account_id", "stripe_customer_id", name="uq_stripe_customer_account_id"
        ),
        CheckConstraint(
            "creation_status IN ('creating', 'ready', 'unknown')",
            name="ck_stripe_customer_creation_status",
        ),
        Index("ix_stripe_customer_account_user", "stripe_account_id", "user_id"),
    )


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    product_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("products.id"), nullable=False
    )
    sku_snapshot: Mapped[str] = mapped_column(String(32), nullable=False)
    name_snapshot: Mapped[str] = mapped_column(String(80), nullable=False)
    price_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    gems: Mapped[int] = mapped_column(Integer, nullable=False)
    stripe_account_id: Mapped[str] = mapped_column(String(64), nullable=False)
    stripe_product_id: Mapped[str] = mapped_column(String(120), nullable=False)
    stripe_price_id: Mapped[str] = mapped_column(String(120), nullable=False)
    stripe_customer_id: Mapped[str | None] = mapped_column(String(120))
    checkout_session_id: Mapped[str | None] = mapped_column(String(120))
    payment_intent_id: Mapped[str | None] = mapped_column(String(120))
    idempotency_key: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    request_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    checkout_status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    payment_status: Mapped[str] = mapped_column(String(32), nullable=False, default="unpaid")
    fulfillment_status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    session_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    __table_args__ = (
        UniqueConstraint(
            "stripe_account_id",
            "checkout_session_id",
            name="uq_orders_account_checkout_session",
        ),
        UniqueConstraint(
            "stripe_account_id",
            "payment_intent_id",
            name="uq_orders_account_payment_intent",
        ),
        CheckConstraint("price_cents > 0", name="ck_orders_positive_price"),
        CheckConstraint("gems > 0", name="ck_orders_positive_gems"),
        CheckConstraint(
            "checkout_status IN ('pending', 'creating', 'created', 'unknown')",
            name="ck_orders_checkout_status",
        ),
        CheckConstraint(
            "status IN ('pending', 'paid', 'failed', 'canceled', 'expired')",
            name="ck_orders_status",
        ),
        CheckConstraint(
            "fulfillment_status IN ('pending', 'processing', 'fulfilled', 'review', 'failed')",
            name="ck_orders_fulfillment_status",
        ),
        Index("ix_orders_user_created", "user_id", "created_at"),
        Index("ix_orders_user_status", "user_id", "status"),
    )


class WebhookEvent(Base):
    __tablename__ = "stripe_webhook_events"

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    stripe_account_id: Mapped[str] = mapped_column(String(64), nullable=False)
    stripe_event_id: Mapped[str] = mapped_column(String(120), nullable=False)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    related_resource_id: Mapped[str | None] = mapped_column(String(120))
    stripe_event_created_at: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="received")
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    processing_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_code: Mapped[str | None] = mapped_column(String(80))

    __table_args__ = (
        UniqueConstraint(
            "stripe_account_id", "stripe_event_id", name="uq_stripe_webhook_account_event"
        ),
        CheckConstraint(
            "status IN ('received', 'processing', 'retry', 'completed', 'failed', 'review')",
            name="ck_stripe_webhook_event_status",
        ),
        CheckConstraint("retry_count >= 0", name="ck_stripe_webhook_event_retry_count"),
        Index("ix_stripe_webhook_event_queue", "status", "next_attempt_at", "received_at"),
    )


class UserSubscription(Base):
    __tablename__ = "user_subscriptions"

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    stripe_account_id: Mapped[str] = mapped_column(String(64), nullable=False)
    stripe_customer_id: Mapped[str] = mapped_column(String(120), nullable=False)
    stripe_subscription_id: Mapped[str] = mapped_column(String(120), nullable=False)
    stripe_item_id: Mapped[str] = mapped_column(String(120), nullable=False)
    stripe_product_id: Mapped[str] = mapped_column(String(120), nullable=False)
    stripe_price_id: Mapped[str] = mapped_column(String(120), nullable=False)
    checkout_session_id: Mapped[str | None] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    current_period_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    current_period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paid_through_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_at_period_end: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    cancel_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancellation_idempotency_key: Mapped[str | None] = mapped_column(String(255))
    last_event_created_at: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    __table_args__ = (
        UniqueConstraint(
            "stripe_account_id",
            "stripe_subscription_id",
            name="uq_user_subscription_account_subscription",
        ),
        UniqueConstraint(
            "stripe_account_id",
            "stripe_customer_id",
            "stripe_subscription_id",
            name="uq_user_subscription_account_customer_subscription",
        ),
        CheckConstraint(
            "status IN ('incomplete', 'incomplete_expired', 'trialing', 'active', "
            "'past_due', 'unpaid', 'paused', 'canceled')",
            name="ck_user_subscription_status",
        ),
        Index("ix_user_subscription_user_updated", "user_id", "updated_at"),
        Index(
            "uq_user_subscription_user_account_active",
            "user_id",
            "stripe_account_id",
            unique=True,
            postgresql_where=text(
                "status IN ('incomplete', 'trialing', 'active', 'past_due', 'unpaid', 'paused')"
            ),
        ),
    )


class SubscriptionCheckoutAttempt(Base):
    __tablename__ = "subscription_checkout_attempts"

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    stripe_account_id: Mapped[str] = mapped_column(String(64), nullable=False)
    stripe_customer_id: Mapped[str] = mapped_column(String(120), nullable=False)
    stripe_product_id: Mapped[str] = mapped_column(String(120), nullable=False)
    stripe_price_id: Mapped[str] = mapped_column(String(120), nullable=False)
    checkout_session_id: Mapped[str | None] = mapped_column(String(120))
    stripe_subscription_id: Mapped[str | None] = mapped_column(String(120))
    idempotency_key: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    request_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    session_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    __table_args__ = (
        UniqueConstraint(
            "stripe_account_id",
            "checkout_session_id",
            name="uq_subscription_attempt_account_session",
        ),
        UniqueConstraint(
            "stripe_account_id",
            "stripe_subscription_id",
            name="uq_subscription_attempt_account_subscription",
        ),
        CheckConstraint(
            "status IN ('pending', 'creating', 'created', 'unknown', 'expired', 'completed')",
            name="ck_subscription_attempt_status",
        ),
        Index(
            "uq_subscription_attempt_user_account_active",
            "user_id",
            "stripe_account_id",
            unique=True,
            postgresql_where=text("status IN ('pending', 'creating', 'created', 'unknown')"),
        ),
        Index(
            "ix_subscription_attempt_account_session", "stripe_account_id", "checkout_session_id"
        ),
    )


class SubscriptionInvoiceFulfillment(Base):
    __tablename__ = "subscription_invoice_fulfillments"

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    subscription_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("user_subscriptions.id", ondelete="CASCADE"),
        nullable=False,
    )
    stripe_account_id: Mapped[str] = mapped_column(String(64), nullable=False)
    stripe_invoice_id: Mapped[str] = mapped_column(String(120), nullable=False)
    stripe_subscription_id: Mapped[str] = mapped_column(String(120), nullable=False)
    stripe_payment_intent_id: Mapped[str | None] = mapped_column(String(120))
    stripe_invoice_payment_id: Mapped[str | None] = mapped_column(String(120))
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    amount_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    gems: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="processing")
    stripe_event_id: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    __table_args__ = (
        UniqueConstraint(
            "stripe_account_id", "stripe_invoice_id", name="uq_subscription_invoice_account_invoice"
        ),
        UniqueConstraint(
            "stripe_account_id",
            "stripe_subscription_id",
            "period_start",
            "period_end",
            name="uq_subscription_invoice_account_period",
        ),
        UniqueConstraint(
            "stripe_account_id",
            "stripe_payment_intent_id",
            name="uq_subscription_invoice_account_payment_intent",
        ),
        CheckConstraint("amount_cents > 0", name="ck_subscription_invoice_positive_amount"),
        CheckConstraint("gems > 0", name="ck_subscription_invoice_positive_gems"),
        CheckConstraint(
            "status IN ('processing', 'fulfilled', 'review', 'failed')",
            name="ck_subscription_invoice_status",
        ),
        Index("ix_subscription_invoice_user_created", "user_id", "created_at"),
    )


class Character(Base):
    __tablename__ = "characters"

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    slug: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    persona_version: Mapped[str] = mapped_column(String(32), nullable=False)
    avatar_ref: Mapped[str] = mapped_column(String(120), nullable=False)
    system_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    model_config_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    owner_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    visibility: Mapped[str] = mapped_column(String(16), nullable=False, default="public")
    workflow_status: Mapped[str] = mapped_column(String(24), nullable=False, default="published")
    personality: Mapped[str | None] = mapped_column(Text)
    background: Mapped[str | None] = mapped_column(Text)
    initial_greeting: Mapped[str | None] = mapped_column(Text)
    moderation_notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    conversations: Mapped[list["Conversation"]] = relationship(back_populates="character")

    __table_args__ = (
        CheckConstraint("slug <> ''", name="ck_characters_non_empty_slug"),
        CheckConstraint("name <> ''", name="ck_characters_non_empty_name"),
        CheckConstraint(
            "visibility IN ('private', 'unlisted', 'public')",
            name="ck_characters_visibility",
        ),
        CheckConstraint(
            "workflow_status IN ("
            "'draft', 'pending_review', 'published', 'rejected', 'suspended', 'archived'"
            ")",
            name="ck_characters_workflow_status",
        ),
        Index("ix_characters_public_catalogue", "published", "visibility", "workflow_status"),
        Index("ix_characters_owner_status", "owner_id", "workflow_status"),
    )


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    character_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("characters.id", ondelete="RESTRICT"),
        nullable=False,
    )
    memory_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    affinity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_affinity_day: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    character: Mapped[Character] = relationship(back_populates="conversations")
    messages: Mapped[list["Message"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint("affinity BETWEEN 0 AND 100", name="ck_conversations_affinity"),
        Index("ix_conversations_user_updated", "user_id", "updated_at"),
    )


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    conversation_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    conversation: Mapped[Conversation] = relationship(back_populates="messages")

    __table_args__ = (
        CheckConstraint("role IN ('user', 'assistant')", name="ck_messages_role"),
        CheckConstraint("char_length(content) > 0", name="ck_messages_non_empty_content"),
        CheckConstraint("char_length(content) <= 16000", name="ck_messages_content_length"),
        Index("ix_messages_conversation_created", "conversation_id", "created_at", "id"),
    )


class AIBudgetDay(Base):
    __tablename__ = "ai_budget_days"

    day: Mapped[date] = mapped_column(Date, primary_key=True)
    reserved_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reserved_cost_microusd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    used_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    used_cost_microusd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    __table_args__ = (
        CheckConstraint("reserved_tokens >= 0", name="ck_ai_budget_reserved_tokens_nonnegative"),
        CheckConstraint(
            "reserved_cost_microusd >= 0", name="ck_ai_budget_reserved_cost_nonnegative"
        ),
        CheckConstraint("used_tokens >= 0", name="ck_ai_budget_used_tokens_nonnegative"),
        CheckConstraint(
            "used_cost_microusd >= 0", name="ck_ai_budget_used_cost_nonnegative"
        ),
    )


class AIRequest(Base):
    __tablename__ = "ai_requests"

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    conversation_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    character_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("characters.id", ondelete="RESTRICT"),
        nullable=False,
    )
    request_key: Mapped[str] = mapped_column(String(255), nullable=False)
    request_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="reserved")
    cost: Mapped[int] = mapped_column(Integer, nullable=False)
    debit_reference: Mapped[str] = mapped_column(String(180), nullable=False, unique=True)
    refund_reference: Mapped[str | None] = mapped_column(String(180), unique=True)
    user_message_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("messages.id", ondelete="SET NULL")
    )
    assistant_message_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("messages.id", ondelete="SET NULL")
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    provider_model: Mapped[str | None] = mapped_column(String(64))
    usage_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    budget_day: Mapped[date | None] = mapped_column(Date)
    budget_reserved_tokens: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    budget_reserved_cost_microusd: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, server_default="0"
    )
    budget_reconciled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(String(80))
    lease_token: Mapped[str | None] = mapped_column(String(64))
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint("user_id", "request_key", name="uq_ai_requests_user_request_key"),
        CheckConstraint(
            "status IN ('reserved', 'generating', 'completed', 'refunded')",
            name="ck_ai_requests_status",
        ),
        CheckConstraint("cost > 0", name="ck_ai_requests_positive_cost"),
        CheckConstraint(
            "budget_reserved_tokens >= 0", name="ck_ai_requests_budget_tokens_nonnegative"
        ),
        CheckConstraint(
            "budget_reserved_cost_microusd >= 0",
            name="ck_ai_requests_budget_cost_nonnegative",
        ),
        Index("ix_ai_requests_conversation_created", "conversation_id", "created_at"),
        Index("ix_ai_requests_recovery", "status", "lease_expires_at"),
        Index(
            "uq_ai_requests_user_active",
            "user_id",
            unique=True,
            postgresql_where=text("status IN ('reserved', 'generating')"),
        ),
    )


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_id: Mapped[str | None] = mapped_column(String(180))
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    __table_args__ = (Index("ix_audit_logs_created", "created_at"),)


class ConversationSummary(Base):
    __tablename__ = "conversation_summaries"

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    conversation_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    covered_message_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    covered_through_message_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("messages.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    __table_args__ = (
        UniqueConstraint("conversation_id", "version", name="uq_conversation_summary_version"),
        CheckConstraint("version > 0", name="ck_conversation_summary_version_positive"),
        CheckConstraint(
            "covered_message_count >= 0", name="ck_conversation_summary_coverage_nonnegative"
        ),
        Index("ix_conversation_summaries_latest", "conversation_id", "version"),
    )


class Memory(Base):
    __tablename__ = "memories"

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    character_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("characters.id", ondelete="SET NULL")
    )
    conversation_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("conversations.id", ondelete="CASCADE")
    )
    source_message_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("messages.id", ondelete="SET NULL")
    )
    memory_type: Mapped[str] = mapped_column(String(32), nullable=False, default="fact")
    content: Mapped[str] = mapped_column(Text, nullable=False)
    importance: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint(
            "char_length(content) BETWEEN 1 AND 1000", name="ck_memories_content_length"
        ),
        CheckConstraint("importance BETWEEN 1 AND 5", name="ck_memories_importance"),
        Index("ix_memories_user_active", "user_id", "active", "updated_at"),
        Index("ix_memories_character_active", "user_id", "character_id", "active"),
    )


class Affinity(Base):
    __tablename__ = "affinities"

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    character_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("characters.id", ondelete="RESTRICT"),
        nullable=False,
    )
    score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_interaction_day: Mapped[date | None] = mapped_column(Date)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    __table_args__ = (
        UniqueConstraint("user_id", "character_id", name="uq_affinity_user_character"),
        CheckConstraint("score BETWEEN 0 AND 100", name="ck_affinity_score"),
        Index("ix_affinity_user_updated", "user_id", "updated_at"),
    )


class AffinityEvent(Base):
    __tablename__ = "affinity_events"

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    character_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("characters.id", ondelete="RESTRICT"),
        nullable=False,
    )
    conversation_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("conversations.id", ondelete="SET NULL")
    )
    ai_request_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("ai_requests.id", ondelete="SET NULL"), unique=True
    )
    idempotency_key: Mapped[str] = mapped_column(String(180), nullable=False, unique=True)
    delta: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    __table_args__ = (
        CheckConstraint("delta <> 0", name="ck_affinity_event_nonzero_delta"),
        Index("ix_affinity_events_user_character", "user_id", "character_id", "created_at"),
    )


class NarrativeState(Base):
    __tablename__ = "narrative_states"

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    character_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("characters.id", ondelete="RESTRICT"),
        nullable=False,
    )
    state_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    milestone: Mapped[str] = mapped_column(String(64), nullable=False, default="beginning")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    __table_args__ = (
        UniqueConstraint("user_id", "character_id", name="uq_narrative_user_character"),
        CheckConstraint("version > 0", name="ck_narrative_version_positive"),
    )


class CharacterBlock(Base):
    __tablename__ = "character_blocks"

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    character_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("characters.id", ondelete="RESTRICT"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    __table_args__ = (
        UniqueConstraint("user_id", "character_id", name="uq_character_block_user_character"),
    )


class CharacterReport(Base):
    __tablename__ = "character_reports"

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    reporter_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    character_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("characters.id", ondelete="CASCADE"),
        nullable=False,
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    moderator_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    decision_note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    __table_args__ = (
        UniqueConstraint("reporter_id", "character_id", name="uq_character_reporter_character"),
        CheckConstraint(
            "status IN ('pending', 'reviewed', 'dismissed')", name="ck_character_report_status"
        ),
        CheckConstraint(
            "char_length(reason) BETWEEN 1 AND 1000", name="ck_character_report_reason"
        ),
        Index("ix_character_reports_status_created", "status", "created_at"),
    )
