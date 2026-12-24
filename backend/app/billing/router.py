from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import current_user, require_csrf
from app.core.config import Settings, get_settings
from app.core.errors import ApiProblem
from app.core.rate_limit import SlidingWindowLimiter
from app.db.models import Order, Product, User
from app.db.session import get_db

from .checkout import CheckoutService
from .portal import create_portal
from .schemas import (
    CheckoutIn,
    CheckoutOut,
    OrderOut,
    ProductOut,
    SubscriptionAttemptOut,
    SubscriptionCheckoutOut,
    SubscriptionOut,
)
from .subscriptions import (
    SubscriptionCheckoutService,
    cancel_subscription,
    subscription_attempt_payload,
    subscription_payload,
)
from .webhooks import router as webhook_router

router = APIRouter(prefix="/billing", tags=["billing"])
router.include_router(webhook_router)
_checkout_limiters: dict[tuple[int, int], SlidingWindowLimiter] = {}


def checkout_limiter(settings: Settings) -> SlidingWindowLimiter:
    key = (settings.checkout_rate_limit, settings.checkout_rate_window_seconds)
    limiter = _checkout_limiters.get(key)
    if limiter is None:
        limiter = SlidingWindowLimiter(*key)
        _checkout_limiters[key] = limiter
    return limiter


@router.get("/products", response_model=list[ProductOut])
def products(db: Session = Depends(get_db)) -> list[dict[str, object]]:
    rows = list(
        db.execute(
            select(Product).where(Product.active.is_(True)).order_by(Product.price_cents)
        ).scalars()
    )
    return [
        {
            "sku": row.sku,
            "name": row.name,
            "price_cents": row.price_cents,
            "currency": row.currency,
            "gems": row.gems,
            "subscription": row.product_type == "recurring",
        }
        for row in rows
    ]


@router.get("/subscription", response_model=SubscriptionOut)
def subscription(
    user: User = Depends(current_user), db: Session = Depends(get_db)
) -> dict[str, object]:
    return subscription_payload(db, user)


@router.post("/subscription/checkout", response_model=SubscriptionCheckoutOut)
def subscription_checkout(
    request: Request,
    _: None = Depends(require_csrf),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> dict[str, str]:
    key = _validated_idempotency_key(idempotency_key)
    host = request.client.host if request.client else "unknown"
    if not checkout_limiter(settings).allow(f"{host}:{user.id}:premium"):
        raise ApiProblem("rate_limited", 429, "Too many checkout attempts.")
    _attempt, checkout_url = SubscriptionCheckoutService(db, settings, user).create(key)
    return {"checkout_url": checkout_url}


@router.get("/subscription/attempts/{attempt_id}", response_model=SubscriptionAttemptOut)
def subscription_attempt(
    attempt_id: str,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    try:
        parsed_id = UUID(attempt_id)
    except ValueError:
        raise ApiProblem("subscription_attempt_not_found", 404, "Subscription not found.") from None
    return subscription_attempt_payload(db, user, parsed_id)


@router.post("/subscription/cancel", response_model=SubscriptionOut)
def subscription_cancel(
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    _: None = Depends(require_csrf),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, object]:
    return cancel_subscription(db, settings, user, _validated_idempotency_key(idempotency_key))


@router.post("/checkout", response_model=CheckoutOut)
def checkout(
    payload: CheckoutIn,
    request: Request,
    _: None = Depends(require_csrf),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> dict[str, object]:
    key = _validated_idempotency_key(idempotency_key)
    host = request.client.host if request.client else "unknown"
    if not checkout_limiter(settings).allow(f"{host}:{user.id}"):
        raise ApiProblem("rate_limited", 429, "Too many checkout attempts.")
    result = CheckoutService(db, settings, user).create(payload.sku, key)
    return {"order_id": result.order.id, "checkout_url": result.checkout_url}


@router.get("/orders", response_model=list[OrderOut])
def orders(
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[dict[str, object]]:
    return [_order_payload(order) for order in CheckoutService(db, settings, user).list_orders()]


@router.get("/orders/{order_id}", response_model=OrderOut)
def order_status(
    order_id: str,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, object]:
    try:
        parsed_id = UUID(order_id)
    except ValueError:
        raise ApiProblem("order_not_found", 404, "Order not found.") from None
    return _order_payload(CheckoutService(db, settings, user).get(parsed_id))


def _order_payload(order: Order) -> dict[str, object]:
    return {
        "id": order.id,
        "sku": order.sku_snapshot,
        "status": order.status,
        "payment_status": order.payment_status,
        "fulfillment_status": order.fulfillment_status,
        "gems": order.gems,
        "price_cents": order.price_cents,
        "currency": order.currency,
        "created_at": order.created_at,
    }


def _validated_idempotency_key(idempotency_key: str | None) -> str:
    if (
        not idempotency_key
        or len(idempotency_key) > 255
        or any(ord(character) < 33 or ord(character) > 126 for character in idempotency_key)
    ):
        raise ApiProblem("idempotency_key_invalid", 422, "A valid idempotency key is required.")
    return idempotency_key


@router.post("/portal", response_model=dict[str, str])
def portal(
    request: Request,
    _: None = Depends(require_csrf),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    if not checkout_limiter(settings).allow(f"portal:{user.id}"):
        raise ApiProblem("rate_limited", 429)
    return {"portal_url": create_portal(db, settings, user)}
