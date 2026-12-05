"""Add provider usage accounting and daily AI budget reservations."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_ai_provider_cost"
down_revision: str | None = "0006_ai_conversation_engine"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ai_budget_days",
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("reserved_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("reserved_cost_microusd", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("used_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("used_cost_microusd", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "reserved_tokens >= 0", name="ck_ai_budget_reserved_tokens_nonnegative"
        ),
        sa.CheckConstraint(
            "reserved_cost_microusd >= 0", name="ck_ai_budget_reserved_cost_nonnegative"
        ),
        sa.CheckConstraint("used_tokens >= 0", name="ck_ai_budget_used_tokens_nonnegative"),
        sa.CheckConstraint(
            "used_cost_microusd >= 0", name="ck_ai_budget_used_cost_nonnegative"
        ),
        sa.PrimaryKeyConstraint("day"),
    )
    op.add_column(
        "ai_requests",
        sa.Column("budget_day", sa.Date(), nullable=True),
    )
    op.add_column(
        "ai_requests",
        sa.Column(
            "budget_reserved_tokens", sa.Integer(), nullable=False, server_default="0"
        ),
    )
    op.add_column(
        "ai_requests",
        sa.Column(
            "budget_reserved_cost_microusd", sa.BigInteger(), nullable=False, server_default="0"
        ),
    )
    op.add_column(
        "ai_requests",
        sa.Column("budget_reconciled_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_check_constraint(
        "ck_ai_requests_budget_tokens_nonnegative",
        "ai_requests",
        "budget_reserved_tokens >= 0",
    )
    op.create_check_constraint(
        "ck_ai_requests_budget_cost_nonnegative",
        "ai_requests",
        "budget_reserved_cost_microusd >= 0",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_ai_requests_budget_cost_nonnegative", "ai_requests", type_="check"
    )
    op.drop_constraint(
        "ck_ai_requests_budget_tokens_nonnegative", "ai_requests", type_="check"
    )
    op.drop_column("ai_requests", "budget_reconciled_at")
    op.drop_column("ai_requests", "budget_reserved_cost_microusd")
    op.drop_column("ai_requests", "budget_reserved_tokens")
    op.drop_column("ai_requests", "budget_day")
    op.drop_table("ai_budget_days")
