from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ProductOut(BaseModel):
    sku: str
    name: str
    price_cents: int = Field(serialization_alias="priceCents")
    currency: str
    gems: int
    subscription: bool

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class CheckoutIn(BaseModel):
    sku: str = Field(min_length=1, max_length=32)

    @field_validator("sku")
    @classmethod
    def normalize_sku(cls, value: str) -> str:
        return value.strip().lower()


class CheckoutOut(BaseModel):
    order_id: UUID
    checkout_url: str


class SubscriptionCheckoutOut(BaseModel):
    checkout_url: str


class SubscriptionAttemptOut(BaseModel):
    id: UUID
    status: Literal["pending", "processing", "fulfilled", "review", "failed", "expired"]
    gems: int
    created_at: datetime = Field(serialization_alias="createdAt")

    model_config = ConfigDict(populate_by_name=True)


class SubscriptionOut(BaseModel):
    status: str
    current_period_start: str | None = Field(default=None, serialization_alias="currentPeriodStart")
    current_period_end: str | None = Field(default=None, serialization_alias="currentPeriodEnd")
    paid_through_at: str | None = Field(default=None, serialization_alias="paidThroughAt")
    renews_at: str | None = Field(default=None, serialization_alias="renewsAt")
    cancel_at_period_end: bool = Field(serialization_alias="cancelAtPeriodEnd")
    cancel_at: str | None = Field(default=None, serialization_alias="cancelAt")
    checkout_pending: bool = Field(serialization_alias="checkoutPending")
    last_invoice_status: str | None = Field(default=None, serialization_alias="lastInvoiceStatus")

    model_config = ConfigDict(populate_by_name=True)


class OrderOut(BaseModel):
    id: UUID
    sku: str
    status: str
    payment_status: str = Field(serialization_alias="paymentStatus")
    fulfillment_status: str = Field(serialization_alias="fulfillmentStatus")
    gems: int
    price_cents: int = Field(serialization_alias="priceCents")
    currency: str
    created_at: datetime = Field(serialization_alias="createdAt")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)
