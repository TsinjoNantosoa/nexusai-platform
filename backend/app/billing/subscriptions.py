from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlparse
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ApiProblem
from app.db.models import (
    Product,
    StripeCatalogueMapping,
    StripeCustomerMapping,
    SubscriptionCheckoutAttempt,
    SubscriptionInvoiceFulfillment,
    User,
    UserSubscription,
    WebhookEvent,
    utcnow,
)
from app.wallet.service import apply_movement

from .catalogue import (
    APPROVED_CATALOGUE,
    CATALOGUE_VERSION,
    CatalogueBootstrapError,
    _account_identity,
)
from .checkout import CheckoutService
from .stripe_client import StripeClient, StripeClientError, StripeGateway

PREMIUM_SKU = "premium"
PREMIUM_STATUS = {
    "incomplete",
    "incomplete_expired",
    "trialing",
    "active",
    "past_due",
    "unpaid",
    "paused",
    "canceled",
}
OPEN_SUBSCRIPTION_STATUS = {"incomplete", "trialing", "active", "past_due", "unpaid", "paused"}
ACTIVE_ATTEMPT_STATUS = {"pending", "creating", "created", "unknown"}
CHECKOUT_EXPIRATION = timedelta(minutes=30)


class SubscriptionRetryableError(RuntimeError):
    def __init__(self, code: str) -> None:
        self.code = code[:80]
        super().__init__(self.code)


class SubscriptionFinancialReviewError(RuntimeError):
    def __init__(self, code: str) -> None:
        self.code = code[:80]
        super().__init__(self.code)


@dataclass(frozen=True)
class PremiumMapping:
    product: Product
    mapping: StripeCatalogueMapping


@dataclass(frozen=True)
class SubscriptionResource:
    subscription_id: str
    customer_id: str
    item_id: str
    product_id: str
    price_id: str
    status: str
    period_start: datetime | None
    period_end: datetime | None
    cancel_at_period_end: bool
    cancel_at: datetime | None


@dataclass(frozen=True)
class InvoiceEvidence:
    invoice_id: str
    subscription_id: str
    customer_id: str
    item_id: str
    product_id: str
    price_id: str
    period_start: datetime
    period_end: datetime
    payment_intent_id: str | None
    invoice_payment_id: str | None


class SubscriptionCheckoutService:
    def __init__(self, db: Session, settings: Settings, user: User) -> None:
        self.db = db
        self.settings = settings
        self.user_id = user.id

    def create(self, idempotency_key: str) -> tuple[SubscriptionCheckoutAttempt, str]:
        gateway, account_id = self._gateway_and_account()
        premium = self._premium_mapping(gateway, account_id)
        checkout_service = CheckoutService(self.db, self.settings, self._user())
        customer_id = checkout_service._ensure_customer(gateway, account_id)
        fingerprint = _subscription_fingerprint()
        self.db.rollback()
        existing = self.db.execute(
            select(SubscriptionCheckoutAttempt).where(
                SubscriptionCheckoutAttempt.idempotency_key == idempotency_key
            )
        ).scalar_one_or_none()
        if existing is not None:
            self._assert_attempt_owner(existing, fingerprint)
            return self._existing_checkout(existing, gateway, customer_id)

        active_subscription = self.db.execute(
            select(UserSubscription).where(
                UserSubscription.user_id == self.user_id,
                UserSubscription.stripe_account_id == account_id,
                UserSubscription.status.in_(OPEN_SUBSCRIPTION_STATUS),
            )
        ).scalar_one_or_none()
        if active_subscription is not None:
            raise ApiProblem(
                "subscription_already_exists",
                409,
                "A Premium subscription is already active or being activated.",
            )
        active_attempt = self.db.execute(
            select(SubscriptionCheckoutAttempt).where(
                SubscriptionCheckoutAttempt.user_id == self.user_id,
                SubscriptionCheckoutAttempt.stripe_account_id == account_id,
                SubscriptionCheckoutAttempt.status.in_(ACTIVE_ATTEMPT_STATUS),
            )
        ).scalar_one_or_none()
        if active_attempt is not None:
            if active_attempt.status == "created" and active_attempt.checkout_session_id:
                return self._existing_checkout(active_attempt, gateway, customer_id)
            if active_attempt.status == "unknown":
                raise ApiProblem(
                    "subscription_checkout_recovery_required",
                    409,
                    "The previous Premium checkout requires recovery.",
                )
            raise ApiProblem(
                "subscription_checkout_in_progress",
                409,
                "A Premium checkout is already in progress.",
            )

        self.db.rollback()
        try:
            with self.db.begin():
                self.db.execute(
                    select(User).where(User.id == self.user_id).with_for_update()
                ).scalar_one()
                attempt = SubscriptionCheckoutAttempt(
                    user_id=self.user_id,
                    stripe_account_id=account_id,
                    stripe_customer_id=customer_id,
                    stripe_product_id=premium.mapping.stripe_product_id,
                    stripe_price_id=premium.mapping.stripe_price_id,
                    idempotency_key=idempotency_key,
                    request_fingerprint=fingerprint,
                    status="creating",
                )
                self.db.add(attempt)
                self.db.flush()
        except IntegrityError:
            self.db.rollback()
            raise ApiProblem(
                "subscription_checkout_in_progress",
                409,
                "A Premium checkout is already in progress.",
            ) from None

        expires_at = datetime.now(UTC) + CHECKOUT_EXPIRATION
        try:
            session = gateway.create_checkout_session(
                self._session_params(attempt, customer_id, expires_at),
                f"nexusai-subscription-checkout-{attempt.id}",
            )
            checkout_url = _validate_subscription_session(
                session,
                attempt,
                customer_id,
                expected_status="open",
            )
        except ApiProblem:
            self._mark_attempt_unknown(attempt.id)
            raise
        except StripeClientError:
            self._mark_attempt_unknown(attempt.id)
            raise ApiProblem(
                "subscription_checkout_recovery_required",
                503,
                "The Premium checkout could not be confirmed safely.",
            ) from None
        except Exception:
            self._mark_attempt_unknown(attempt.id)
            raise ApiProblem(
                "subscription_checkout_recovery_required",
                503,
                "The Premium checkout could not be confirmed safely.",
            ) from None

        self.db.rollback()
        try:
            with self.db.begin():
                stored = self.db.execute(
                    select(SubscriptionCheckoutAttempt)
                    .where(SubscriptionCheckoutAttempt.id == attempt.id)
                    .with_for_update()
                ).scalar_one()
                stored.checkout_session_id = _resource_id(session.get("id"))
                stored.session_expires_at = (
                    _timestamp_datetime(session.get("expires_at")) or expires_at
                )
                stored.status = "created"
        except Exception:
            self._mark_attempt_unknown(attempt.id)
            raise ApiProblem(
                "subscription_checkout_recovery_required",
                503,
                "The Premium checkout was created but not persisted safely.",
            ) from None
        self.db.refresh(attempt)
        return attempt, checkout_url

    def _gateway_and_account(self) -> tuple[StripeGateway, str]:
        try:
            gateway: StripeGateway = StripeClient(self.settings)
            account_id = _account_identity(gateway.account())
            return gateway, account_id
        except (CatalogueBootstrapError, StripeClientError, ValueError):
            raise ApiProblem(
                "stripe_unavailable",
                503,
                "Premium subscriptions are not available in the configured Sandbox.",
            ) from None

    def _premium_mapping(self, gateway: StripeGateway, account_id: str) -> PremiumMapping:
        specification = APPROVED_CATALOGUE[PREMIUM_SKU]
        product = self.db.execute(
            select(Product).where(Product.sku == PREMIUM_SKU, Product.active.is_(True))
        ).scalar_one_or_none()
        if product is None or (
            product.product_type != "recurring"
            or product.price_cents != specification.price_cents
            or product.currency.lower() != specification.currency
            or product.gems != specification.gems
        ):
            raise ApiProblem("catalogue_conflict", 409, "The Premium catalogue is inconsistent.")
        mapping = self.db.execute(
            select(StripeCatalogueMapping).where(
                StripeCatalogueMapping.product_id == product.id,
                StripeCatalogueMapping.stripe_account_id == account_id,
                StripeCatalogueMapping.catalogue_version == CATALOGUE_VERSION,
            )
        ).scalar_one_or_none()
        if mapping is None:
            raise ApiProblem("catalogue_mapping_missing", 503, "Premium is not ready for Checkout.")
        try:
            stripe_product = dict(gateway.retrieve_product(mapping.stripe_product_id))
            stripe_price = dict(gateway.retrieve_price(mapping.stripe_price_id))
        except StripeClientError:
            raise ApiProblem("stripe_unavailable", 503, "Premium cannot be verified now.") from None
        _validate_sandbox_resource(stripe_product, "product")
        _validate_sandbox_resource(stripe_price, "price")
        _validate_premium_price(stripe_price, mapping, product)
        if (
            stripe_product.get("id") != mapping.stripe_product_id
            or stripe_product.get("active") is not True
        ):
            raise ApiProblem(
                "stripe_resource_invalid", 409, "The Premium Sandbox product is invalid."
            )
        return PremiumMapping(product, mapping)

    def _existing_checkout(
        self,
        attempt: SubscriptionCheckoutAttempt,
        gateway: StripeGateway,
        customer_id: str,
    ) -> tuple[SubscriptionCheckoutAttempt, str]:
        if attempt.user_id != self.user_id or attempt.stripe_customer_id != customer_id:
            raise ApiProblem("idempotency_conflict", 409, "The idempotency key is not yours.")
        if not attempt.checkout_session_id:
            if attempt.status == "unknown":
                raise ApiProblem(
                    "subscription_checkout_recovery_required",
                    409,
                    "The Premium checkout requires recovery.",
                )
            raise ApiProblem(
                "subscription_checkout_in_progress", 409, "The Premium checkout is in progress."
            )
        try:
            session = gateway.retrieve_checkout_session(attempt.checkout_session_id)
            url = _validate_subscription_session(
                session,
                attempt,
                customer_id,
                expected_status="open",
            )
        except ApiProblem as error:
            if error.code == "checkout_expired":
                self._mark_attempt_expired(attempt.id)
            raise
        except StripeClientError:
            raise ApiProblem(
                "subscription_checkout_recovery_required",
                503,
                "The Premium checkout could not be recovered.",
            ) from None
        return attempt, url

    def _reserve_user(self) -> User:
        self.db.rollback()
        return self.db.execute(select(User).where(User.id == self.user_id)).scalar_one()

    def _user(self) -> User:
        return self._reserve_user()

    @staticmethod
    def _assert_attempt_owner(attempt: SubscriptionCheckoutAttempt, fingerprint: str) -> None:
        if attempt.request_fingerprint != fingerprint:
            raise ApiProblem(
                "idempotency_conflict", 409, "The idempotency key is bound to another request."
            )

    def _session_params(
        self, attempt: SubscriptionCheckoutAttempt, customer_id: str, expires_at: datetime
    ) -> dict[str, Any]:
        base = self.settings.frontend_base_url
        return {
            "mode": "subscription",
            "customer": customer_id,
            "line_items": [{"price": attempt.stripe_price_id, "quantity": 1}],
            "success_url": (
                f"{base}/billing/success?subscription_attempt={attempt.id}"
                "&session_id={CHECKOUT_SESSION_ID}"
            ),
            "cancel_url": f"{base}/billing/cancel?subscription_attempt={attempt.id}",
            "client_reference_id": str(attempt.id),
            "metadata": {
                "nexusai_subscription_attempt_id": str(attempt.id),
                "nexusai_sku": PREMIUM_SKU,
            },
            "subscription_data": {
                "metadata": {
                    "nexusai_subscription_attempt_id": str(attempt.id),
                    "nexusai_sku": PREMIUM_SKU,
                }
            },
            "expires_at": int(expires_at.timestamp()),
            "allow_promotion_codes": False,
            "adaptive_pricing": {"enabled": False},
        }

    def _mark_attempt_unknown(self, attempt_id: UUID) -> None:
        self._set_attempt_status(attempt_id, "unknown")

    def _mark_attempt_expired(self, attempt_id: UUID) -> None:
        self._set_attempt_status(attempt_id, "expired")

    def _set_attempt_status(self, attempt_id: UUID, status: str) -> None:
        self.db.rollback()
        try:
            with self.db.begin():
                attempt = self.db.execute(
                    select(SubscriptionCheckoutAttempt)
                    .where(SubscriptionCheckoutAttempt.id == attempt_id)
                    .with_for_update()
                ).scalar_one_or_none()
                if attempt is not None and attempt.status not in {"completed", "expired"}:
                    attempt.status = status
        except Exception:
            self.db.rollback()


class SubscriptionProcessor:
    checkout_events = {
        "checkout.session.completed",
        "checkout.session.expired",
        "checkout.session.async_payment_succeeded",
        "checkout.session.async_payment_failed",
    }
    lifecycle_events = {
        "customer.subscription.created",
        "customer.subscription.updated",
        "customer.subscription.deleted",
        "customer.subscription.paused",
        "customer.subscription.resumed",
    }
    invoice_events = {"invoice.paid", "invoice.payment_failed", "invoice.payment_action_required"}

    def __init__(self, db: Session, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    def process(self, event: WebhookEvent) -> str:
        if event.event_type in self.checkout_events:
            return self._process_checkout_event(event)
        if event.event_type in self.lifecycle_events:
            return self._process_lifecycle_event(event)
        if event.event_type in self.invoice_events:
            return self._process_invoice_event(event)
        self._complete_event(event.id)
        return "unsupported"

    def _process_checkout_event(self, event: WebhookEvent) -> str:
        gateway = self._gateway()
        attempt = self._attempt_by_session(event)
        if attempt is None:
            raise SubscriptionRetryableError("subscription_checkout_mapping_pending")
        if event.event_type == "checkout.session.expired":
            session = self._retrieve_checkout(gateway, attempt, allow_expired=True)
            if session.get("status") != "expired":
                raise SubscriptionFinancialReviewError("checkout_expiry_mismatch")
            self._set_attempt_and_complete(attempt.id, "expired", event.id)
            return "completed"
        if event.event_type == "checkout.session.async_payment_failed":
            session = self._retrieve_checkout(gateway, attempt, allow_expired=True)
            if session.get("payment_status") == "paid":
                raise SubscriptionFinancialReviewError("paid_checkout_received_failed_event")
            status = "expired" if session.get("status") == "expired" else "completed"
            self._set_attempt_and_complete(attempt.id, status, event.id)
            return "completed"
        session = self._retrieve_checkout(gateway, attempt)
        if session.get("status") != "complete":
            raise SubscriptionFinancialReviewError("subscription_checkout_not_complete")
        subscription_id = _resource_id(session.get("subscription"))
        if not subscription_id:
            raise SubscriptionRetryableError("subscription_mapping_pending")
        resource = self._retrieve_subscription(gateway, subscription_id)
        self._sync_subscription(resource, attempt, event.stripe_event_created_at, event)
        self._set_attempt_and_complete(attempt.id, "completed", event.id, subscription_id)
        return "completed"

    def _process_lifecycle_event(self, event: WebhookEvent) -> str:
        if not event.related_resource_id:
            raise SubscriptionFinancialReviewError("subscription_id_missing")
        gateway = self._gateway()
        resource = self._retrieve_subscription(gateway, event.related_resource_id)
        self._sync_subscription(
            resource,
            self._attempt_by_subscription(event, resource),
            event.stripe_event_created_at,
            event,
        )
        self._complete_event(event.id)
        return "completed"

    def _process_invoice_event(self, event: WebhookEvent) -> str:
        if not event.related_resource_id:
            raise SubscriptionFinancialReviewError("invoice_id_missing")
        gateway = self._gateway()
        invoice = self._retrieve_invoice(gateway, event.related_resource_id)
        if invoice.get("id") != event.related_resource_id or invoice.get("livemode") is not False:
            raise SubscriptionFinancialReviewError("invoice_resource_mismatch")
        if event.event_type == "invoice.paid":
            evidence = self._verify_paid_invoice(invoice, gateway)
            subscription = self._subscription_for_invoice(evidence, gateway, event)
            self._fulfill_invoice(subscription, evidence, event)
            return "completed"
        self._record_failed_invoice_state(invoice, gateway, event)
        self._complete_event(event.id)
        return "completed"

    def _verify_paid_invoice(
        self, invoice: Mapping[str, Any], gateway: StripeGateway
    ) -> InvoiceEvidence:
        invoice_id = _resource_id(invoice)
        subscription_id = _resource_id(invoice.get("subscription"))
        customer_id = _resource_id(invoice.get("customer"))
        if (
            invoice.get("object") != "invoice"
            or not invoice_id
            or not invoice_id.startswith("in_")
            or invoice.get("livemode") is not False
            or invoice.get("status") != "paid"
            or invoice.get("paid", True) is not True
            or invoice.get("paid_out_of_band") is True
            or not subscription_id
            or not customer_id
            or str(invoice.get("currency", "")).lower() != "eur"
            or invoice.get("total") != 1999
            or invoice.get("amount_due") != 1999
            or invoice.get("amount_paid") != 1999
            or invoice.get("amount_remaining") != 0
            or invoice.get("billing_reason") not in {"subscription_create", "subscription_cycle"}
        ):
            raise SubscriptionFinancialReviewError("invoice_financial_verification_failed")
        if (
            invoice.get("discount")
            or invoice.get("discounts")
            or invoice.get("total_discount_amounts")
        ):
            raise SubscriptionFinancialReviewError("invoice_discount_not_allowed")
        if invoice.get("total_tax_amounts") or invoice.get("total_taxes") or invoice.get("tax"):
            raise SubscriptionFinancialReviewError("invoice_tax_not_allowed")
        automatic_tax = invoice.get("automatic_tax")
        if isinstance(automatic_tax, Mapping) and automatic_tax.get("enabled") is True:
            raise SubscriptionFinancialReviewError("invoice_tax_not_allowed")
        if invoice.get("starting_balance") not in {None, 0}:
            raise SubscriptionFinancialReviewError("invoice_credit_not_allowed")
        lines = list(gateway.list_invoice_line_items(invoice_id))
        if len(lines) != 1:
            raise SubscriptionFinancialReviewError("invoice_lines_invalid")
        line = dict(lines[0])
        if isinstance(line.get("parent"), Mapping):
            parent = line["parent"]
            details = parent.get("subscription_item_details") or {}
            price_details = (line.get("pricing") or {}).get("price_details") or {}
            if (
                parent.get("type") != "subscription_item_details"
                or details.get("subscription") != subscription_id
                or details.get("proration") is not False
                or line.get("taxes")
                or line.get("discount_amounts")
            ):
                raise SubscriptionFinancialReviewError("invoice_line_invalid")
            line.update(
                type="subscription",
                subscription_item=details.get("subscription_item"),
                price={
                    "id": _resource_id(price_details.get("price")),
                    "product": price_details.get("product"),
                },
                amount_excluding_tax=line.get("amount"),
            )
        price = line.get("price")
        price_id = _resource_id(price)
        product_id = _resource_id(price.get("product")) if isinstance(price, Mapping) else None
        period = line.get("period")
        period_start = (
            _timestamp_datetime(period.get("start")) if isinstance(period, Mapping) else None
        )
        period_end = _timestamp_datetime(period.get("end")) if isinstance(period, Mapping) else None
        if (
            line.get("type") != "subscription"
            or line.get("quantity") != 1
            or line.get("amount") != 1999
            or line.get("amount_excluding_tax") != 1999
            or line.get("proration") is True
            or not price_id
            or not product_id
            or period_start is None
            or period_end is None
            or period_end <= period_start
        ):
            raise SubscriptionFinancialReviewError("invoice_line_invalid")
        try:
            stripe_price = dict(gateway.retrieve_price(price_id))
        except StripeClientError:
            raise
        _validate_sandbox_resource(stripe_price, "price")
        if stripe_price.get("id") != price_id or stripe_price.get("product") != product_id:
            raise SubscriptionFinancialReviewError("invoice_product_mismatch")
        _validate_premium_price(stripe_price, None, None)
        payment_intent_id, invoice_payment_id = _payment_reference(invoice)
        if not payment_intent_id and not invoice_payment_id:
            raise SubscriptionFinancialReviewError("invoice_payment_evidence_missing")
        if invoice_payment_id:
            payment = gateway.retrieve_invoice_payment(invoice_payment_id)
            source = payment.get("payment") or {}
            if (
                payment.get("id") != invoice_payment_id
                or payment.get("object") != "invoice_payment"
                or payment.get("livemode") is not False
                or payment.get("status") != "paid"
                or payment.get("amount_paid") != 1999
                or payment.get("currency") != "eur"
                or _resource_id(payment.get("invoice")) != invoice_id
                or source.get("type") != "payment_intent"
                or not _resource_id(source.get("payment_intent"))
                or (
                    payment_intent_id
                    and _resource_id(source["payment_intent"]) != payment_intent_id
                )
            ):
                raise SubscriptionFinancialReviewError("invoice_payment_verification_failed")
            payment_intent_id = _resource_id(source["payment_intent"])
        if payment_intent_id:
            try:
                payment_intent = dict(gateway.retrieve_payment_intent(payment_intent_id))
            except StripeClientError:
                raise
            if (
                payment_intent.get("object") != "payment_intent"
                or payment_intent.get("id") != payment_intent_id
                or payment_intent.get("livemode") is not False
                or payment_intent.get("status") != "succeeded"
                or payment_intent.get("amount_received", payment_intent.get("amount")) != 1999
                or str(payment_intent.get("currency", "")).lower() != "eur"
                or _resource_id(payment_intent.get("customer")) != customer_id
                or (not invoice_payment_id and payment_intent.get("invoice") != invoice_id)
            ):
                raise SubscriptionFinancialReviewError("invoice_payment_verification_failed")
        return InvoiceEvidence(
            invoice_id,
            subscription_id,
            customer_id,
            _resource_id(line.get("subscription_item")) or _resource_id(line.get("id")) or "",
            product_id,
            price_id,
            period_start,
            period_end,
            payment_intent_id,
            invoice_payment_id,
        )

    def _subscription_for_invoice(
        self, evidence: InvoiceEvidence, gateway: StripeGateway, event: WebhookEvent
    ) -> UserSubscription:
        self.db.rollback()
        subscription = self.db.execute(
            select(UserSubscription).where(
                UserSubscription.stripe_account_id == event.stripe_account_id,
                UserSubscription.stripe_subscription_id == evidence.subscription_id,
            )
        ).scalar_one_or_none()
        resource = self._retrieve_subscription(gateway, evidence.subscription_id)
        if (resource.customer_id, resource.item_id, resource.price_id, resource.product_id) != (
            evidence.customer_id,
            evidence.item_id,
            evidence.price_id,
            evidence.product_id,
        ):
            raise SubscriptionFinancialReviewError("invoice_subscription_mismatch")
        attempt = self._attempt_by_subscription(event, resource)
        if subscription is not None:
            if subscription.stripe_customer_id != evidence.customer_id:
                raise SubscriptionFinancialReviewError("subscription_customer_mismatch")
            self._assert_invoice_resource_matches(subscription, evidence)
            return self._sync_subscription(resource, attempt, event.stripe_event_created_at, event)
        customer_mapping = self.db.execute(
            select(StripeCustomerMapping).where(
                StripeCustomerMapping.stripe_account_id == event.stripe_account_id,
                StripeCustomerMapping.stripe_customer_id == evidence.customer_id,
                StripeCustomerMapping.creation_status == "ready",
            )
        ).scalar_one_or_none()
        if customer_mapping is None and attempt is None:
            raise SubscriptionRetryableError("subscription_mapping_pending")
        user_id = attempt.user_id if attempt is not None else customer_mapping.user_id
        if (
            attempt is not None
            and customer_mapping is not None
            and attempt.user_id != customer_mapping.user_id
        ):
            raise SubscriptionFinancialReviewError("subscription_owner_mismatch")
        subscription = self._sync_subscription(
            resource, attempt, event.stripe_event_created_at, event, user_id
        )
        self._assert_invoice_resource_matches(subscription, evidence)
        return subscription

    def _fulfill_invoice(
        self, subscription: UserSubscription, evidence: InvoiceEvidence, event: WebhookEvent
    ) -> None:
        self.db.rollback()
        with self.db.begin():
            stored_subscription = self.db.execute(
                select(UserSubscription)
                .where(UserSubscription.id == subscription.id)
                .with_for_update()
            ).scalar_one()
            existing = self.db.execute(
                select(SubscriptionInvoiceFulfillment)
                .where(
                    SubscriptionInvoiceFulfillment.stripe_account_id == event.stripe_account_id,
                    SubscriptionInvoiceFulfillment.stripe_invoice_id == evidence.invoice_id,
                )
                .with_for_update()
            ).scalar_one_or_none()
            if existing is not None:
                if existing.status == "fulfilled":
                    event.status = "completed"
                    event.processed_at = utcnow()
                    event.error_code = None
                    return
                if existing.status == "review":
                    raise SubscriptionFinancialReviewError("invoice_already_in_review")
                record = existing
            else:
                record = SubscriptionInvoiceFulfillment(
                    user_id=stored_subscription.user_id,
                    subscription_id=stored_subscription.id,
                    stripe_account_id=event.stripe_account_id,
                    stripe_invoice_id=evidence.invoice_id,
                    stripe_subscription_id=evidence.subscription_id,
                    stripe_payment_intent_id=evidence.payment_intent_id,
                    stripe_invoice_payment_id=evidence.invoice_payment_id,
                    period_start=evidence.period_start,
                    period_end=evidence.period_end,
                    amount_cents=1999,
                    currency="EUR",
                    gems=1500,
                    status="processing",
                    stripe_event_id=event.stripe_event_id,
                )
                self.db.add(record)
                self.db.flush()
            reference = (
                f"stripe_subscription_invoice:{event.stripe_account_id}:{evidence.invoice_id}"
            )
            apply_movement(
                self.db,
                stored_subscription.user_id,
                1500,
                "subscription",
                reference,
                metadata={
                    "stripe_invoice_id": evidence.invoice_id,
                    "stripe_subscription_id": evidence.subscription_id,
                    "stripe_event_id": event.stripe_event_id,
                    "period_start": evidence.period_start.isoformat(),
                    "period_end": evidence.period_end.isoformat(),
                },
            )
            record.status = "fulfilled"
            if (
                stored_subscription.paid_through_at is None
                or evidence.period_end > stored_subscription.paid_through_at
            ):
                stored_subscription.paid_through_at = evidence.period_end
            event.status = "completed"
            event.processed_at = utcnow()
            event.error_code = None

    def _record_failed_invoice_state(
        self, invoice: Mapping[str, Any], gateway: StripeGateway, event: WebhookEvent
    ) -> None:
        subscription_id = _resource_id(invoice.get("subscription"))
        if not subscription_id:
            raise SubscriptionFinancialReviewError("invoice_subscription_missing")
        subscription = self.db.execute(
            select(UserSubscription).where(
                UserSubscription.stripe_account_id == event.stripe_account_id,
                UserSubscription.stripe_subscription_id == subscription_id,
            )
        ).scalar_one_or_none()
        if subscription is None:
            raise SubscriptionRetryableError("subscription_mapping_pending")
        resource = self._retrieve_subscription(gateway, subscription_id)
        self._sync_subscription(resource, None, event.stripe_event_created_at, event)

    def _sync_subscription(
        self,
        resource: SubscriptionResource,
        attempt: SubscriptionCheckoutAttempt | None,
        event_created_at: int | None,
        event: WebhookEvent,
        user_id: UUID | None = None,
    ) -> UserSubscription:
        self.db.rollback()
        existing = self.db.execute(
            select(UserSubscription).where(
                UserSubscription.stripe_account_id == event.stripe_account_id,
                UserSubscription.stripe_subscription_id == resource.subscription_id,
            )
        ).scalar_one_or_none()
        if (
            existing is not None
            and event_created_at is not None
            and existing.last_event_created_at is not None
        ):
            if event_created_at < existing.last_event_created_at:
                return existing
        if existing is None:
            resolved_user_id = user_id or (attempt.user_id if attempt is not None else None)
            if resolved_user_id is None:
                customer = self.db.execute(
                    select(StripeCustomerMapping).where(
                        StripeCustomerMapping.stripe_account_id == event.stripe_account_id,
                        StripeCustomerMapping.stripe_customer_id == resource.customer_id,
                        StripeCustomerMapping.creation_status == "ready",
                    )
                ).scalar_one_or_none()
                resolved_user_id = customer.user_id if customer is not None else None
            if resolved_user_id is None:
                raise SubscriptionRetryableError("subscription_owner_mapping_pending")
            conflicting = self.db.execute(
                select(UserSubscription).where(
                    UserSubscription.user_id == resolved_user_id,
                    UserSubscription.stripe_account_id == event.stripe_account_id,
                    UserSubscription.status.in_(OPEN_SUBSCRIPTION_STATUS),
                )
            ).scalar_one_or_none()
            if conflicting is not None:
                raise SubscriptionFinancialReviewError("duplicate_active_subscription")
            self.db.rollback()
            with self.db.begin():
                existing = UserSubscription(
                    user_id=resolved_user_id,
                    stripe_account_id=event.stripe_account_id,
                    stripe_customer_id=resource.customer_id,
                    stripe_subscription_id=resource.subscription_id,
                    stripe_item_id=resource.item_id,
                    stripe_product_id=resource.product_id,
                    stripe_price_id=resource.price_id,
                    checkout_session_id=attempt.checkout_session_id
                    if attempt is not None
                    else None,
                    status=resource.status,
                    current_period_start=resource.period_start,
                    current_period_end=resource.period_end,
                    cancel_at_period_end=resource.cancel_at_period_end,
                    cancel_at=resource.cancel_at,
                    last_event_created_at=event_created_at,
                )
                self.db.add(existing)
                self.db.flush()
            return existing
        if existing.user_id != (
            user_id or (attempt.user_id if attempt is not None else existing.user_id)
        ):
            raise SubscriptionFinancialReviewError("subscription_owner_mismatch")
        self.db.rollback()
        with self.db.begin():
            stored = self.db.execute(
                select(UserSubscription).where(UserSubscription.id == existing.id).with_for_update()
            ).scalar_one()
            if stored.stripe_customer_id != resource.customer_id:
                raise SubscriptionFinancialReviewError("subscription_customer_mismatch")
            if stored.status == "canceled" or (
                event_created_at is not None
                and stored.last_event_created_at is not None
                and event_created_at < stored.last_event_created_at
            ):
                return stored
            stored.status = resource.status
            stored.stripe_customer_id = resource.customer_id
            stored.stripe_item_id = resource.item_id
            stored.stripe_product_id = resource.product_id
            stored.stripe_price_id = resource.price_id
            if resource.period_start is not None:
                stored.current_period_start = resource.period_start
            if resource.period_end is not None:
                stored.current_period_end = resource.period_end
            stored.cancel_at_period_end = resource.cancel_at_period_end
            stored.cancel_at = resource.cancel_at
            if event_created_at is not None:
                stored.last_event_created_at = max(
                    stored.last_event_created_at or 0, event_created_at
                )
            if attempt is not None and attempt.checkout_session_id:
                stored.checkout_session_id = attempt.checkout_session_id
        self.db.refresh(existing)
        return existing

    def _retrieve_subscription(
        self, gateway: StripeGateway, subscription_id: str
    ) -> SubscriptionResource:
        try:
            resource = dict(gateway.retrieve_subscription(subscription_id))
            price = _subscription_price(resource)
            price_id = _resource_id(price)
            product_id = _resource_id(price.get("product")) if isinstance(price, Mapping) else None
            if not price_id or not product_id:
                raise SubscriptionFinancialReviewError("subscription_price_missing")
            verified_price = dict(gateway.retrieve_price(price_id))
        except SubscriptionFinancialReviewError:
            raise
        except StripeClientError:
            raise
        _validate_sandbox_resource(resource, "subscription")
        if resource.get("object") != "subscription" or resource.get("id") != subscription_id:
            raise SubscriptionFinancialReviewError("subscription_resource_invalid")
        status = resource.get("status")
        customer_id = _resource_id(resource.get("customer"))
        item = _subscription_item(resource)
        if status not in PREMIUM_STATUS or not customer_id or item is None:
            raise SubscriptionFinancialReviewError("subscription_resource_invalid")
        if item.get("quantity") != 1 or _resource_id(item) is None:
            raise SubscriptionFinancialReviewError("subscription_item_invalid")
        _validate_sandbox_resource(verified_price, "price")
        _validate_premium_price(verified_price, None, None)
        if verified_price.get("id") != price_id or verified_price.get("product") != product_id:
            raise SubscriptionFinancialReviewError("subscription_price_mismatch")
        period_start = _timestamp_datetime(resource.get("current_period_start"))
        period_end = _timestamp_datetime(resource.get("current_period_end"))
        if period_start is None:
            period_start = _timestamp_datetime(item.get("current_period_start"))
        if period_end is None:
            period_end = _timestamp_datetime(item.get("current_period_end"))
        return SubscriptionResource(
            subscription_id,
            customer_id,
            _resource_id(item) or "",
            product_id,
            price_id,
            status,
            period_start,
            period_end,
            resource.get("cancel_at_period_end") is True,
            _timestamp_datetime(resource.get("cancel_at")),
        )

    def _retrieve_invoice(self, gateway: StripeGateway, invoice_id: str) -> Mapping[str, Any]:
        try:
            invoice = dict(gateway.retrieve_invoice(invoice_id))
            parent = invoice.get("parent") or {}
            if parent.get("type") == "subscription_details":
                invoice["subscription"] = (parent.get("subscription_details") or {}).get(
                    "subscription"
                )
            return invoice
        except StripeClientError:
            raise

    def _retrieve_checkout(
        self,
        gateway: StripeGateway,
        attempt: SubscriptionCheckoutAttempt,
        *,
        allow_expired: bool = False,
    ) -> Mapping[str, Any]:
        try:
            session = dict(gateway.retrieve_checkout_session(attempt.checkout_session_id or ""))
            _validate_subscription_session(
                session,
                attempt,
                attempt.stripe_customer_id,
                expected_status=None,
                allow_expired=allow_expired,
            )
            return session
        except ApiProblem:
            raise SubscriptionFinancialReviewError("subscription_checkout_mismatch") from None
        except StripeClientError:
            raise

    def _attempt_by_session(self, event: WebhookEvent) -> SubscriptionCheckoutAttempt | None:
        self.db.rollback()
        return self.db.execute(
            select(SubscriptionCheckoutAttempt).where(
                SubscriptionCheckoutAttempt.stripe_account_id == event.stripe_account_id,
                SubscriptionCheckoutAttempt.checkout_session_id == event.related_resource_id,
            )
        ).scalar_one_or_none()

    def _attempt_by_subscription(
        self, event: WebhookEvent, resource: SubscriptionResource
    ) -> SubscriptionCheckoutAttempt | None:
        self.db.rollback()
        attempt = self.db.execute(
            select(SubscriptionCheckoutAttempt).where(
                SubscriptionCheckoutAttempt.stripe_account_id == event.stripe_account_id,
                SubscriptionCheckoutAttempt.stripe_subscription_id == resource.subscription_id,
            )
        ).scalar_one_or_none()
        if attempt is not None:
            return attempt
        metadata = resource
        return (
            self.db.execute(
                select(SubscriptionCheckoutAttempt)
                .where(
                    SubscriptionCheckoutAttempt.stripe_account_id == event.stripe_account_id,
                    SubscriptionCheckoutAttempt.stripe_customer_id == metadata.customer_id,
                )
                .order_by(SubscriptionCheckoutAttempt.created_at.desc())
            )
            .scalars()
            .first()
        )

    def _set_attempt_and_complete(
        self,
        attempt_id: UUID,
        status: str,
        event_id: UUID,
        subscription_id: str | None = None,
    ) -> None:
        self.db.rollback()
        with self.db.begin():
            attempt = self.db.execute(
                select(SubscriptionCheckoutAttempt)
                .where(SubscriptionCheckoutAttempt.id == attempt_id)
                .with_for_update()
            ).scalar_one()
            attempt.status = status
            if subscription_id:
                attempt.stripe_subscription_id = subscription_id
            event = self.db.execute(
                select(WebhookEvent).where(WebhookEvent.id == event_id).with_for_update()
            ).scalar_one()
            event.status = "completed"
            event.processed_at = utcnow()
            event.error_code = None

    def _complete_event(self, event_id: UUID) -> None:
        self.db.rollback()
        with self.db.begin():
            event = self.db.execute(
                select(WebhookEvent).where(WebhookEvent.id == event_id).with_for_update()
            ).scalar_one()
            event.status = "completed"
            event.processed_at = utcnow()
            event.error_code = None

    def _gateway(self) -> StripeGateway:
        try:
            return StripeClient(self.settings)
        except StripeClientError as error:
            raise SubscriptionRetryableError(error.code) from None

    @staticmethod
    def _assert_invoice_resource_matches(
        subscription: UserSubscription, evidence: InvoiceEvidence
    ) -> None:
        if (
            subscription.stripe_customer_id != evidence.customer_id
            or subscription.stripe_product_id != evidence.product_id
            or subscription.stripe_price_id != evidence.price_id
            or subscription.stripe_item_id != evidence.item_id
        ):
            raise SubscriptionFinancialReviewError("invoice_subscription_mismatch")


def subscription_payload(db: Session, user: User) -> dict[str, object]:
    db.rollback()
    subscription = (
        db.execute(
            select(UserSubscription)
            .where(UserSubscription.user_id == user.id)
            .order_by(UserSubscription.updated_at.desc(), UserSubscription.id.desc())
        )
        .scalars()
        .first()
    )
    pending = (
        db.execute(
            select(SubscriptionCheckoutAttempt)
            .where(
                SubscriptionCheckoutAttempt.user_id == user.id,
                SubscriptionCheckoutAttempt.status.in_(ACTIVE_ATTEMPT_STATUS),
            )
            .order_by(SubscriptionCheckoutAttempt.updated_at.desc())
        )
        .scalars()
        .first()
    )
    latest_invoice = None
    if subscription is not None:
        latest_invoice = (
            db.execute(
                select(SubscriptionInvoiceFulfillment)
                .where(SubscriptionInvoiceFulfillment.subscription_id == subscription.id)
                .order_by(SubscriptionInvoiceFulfillment.created_at.desc())
            )
            .scalars()
            .first()
        )
    if subscription is None:
        return {
            "status": "pending" if pending is not None else "free",
            "current_period_start": None,
            "current_period_end": None,
            "paid_through_at": None,
            "renews_at": None,
            "cancel_at_period_end": False,
            "cancel_at": None,
            "checkout_pending": pending is not None,
            "last_invoice_status": None,
        }
    return {
        "status": subscription.status,
        "current_period_start": _isoformat(subscription.current_period_start),
        "current_period_end": _isoformat(subscription.current_period_end),
        "paid_through_at": _isoformat(subscription.paid_through_at),
        "renews_at": _isoformat(subscription.current_period_end),
        "cancel_at_period_end": subscription.cancel_at_period_end,
        "cancel_at": _isoformat(subscription.cancel_at),
        "checkout_pending": pending is not None,
        "last_invoice_status": latest_invoice.status if latest_invoice is not None else None,
    }


def subscription_attempt_payload(db: Session, user: User, attempt_id: UUID) -> dict[str, object]:
    """Read-only state of one Premium checkout, derived only from verified webhooks."""
    attempt = db.execute(
        select(SubscriptionCheckoutAttempt).where(
            SubscriptionCheckoutAttempt.id == attempt_id,
            SubscriptionCheckoutAttempt.user_id == user.id,
        )
    ).scalar_one_or_none()
    if attempt is None:
        raise ApiProblem("subscription_attempt_not_found", 404, "Subscription not found.")
    subscription = _attempt_subscription(db, attempt)
    invoice = None
    if subscription is not None:
        # The first invoice belongs to this checkout; later ones are renewals.
        invoice = (
            db.execute(
                select(SubscriptionInvoiceFulfillment)
                .where(SubscriptionInvoiceFulfillment.subscription_id == subscription.id)
                .order_by(
                    SubscriptionInvoiceFulfillment.period_start,
                    SubscriptionInvoiceFulfillment.created_at,
                )
            )
            .scalars()
            .first()
        )
    return {
        "id": attempt.id,
        "status": _attempt_state(attempt, subscription, invoice, _attempt_in_review(db, attempt)),
        "gems": invoice.gems if invoice is not None and invoice.status == "fulfilled" else 0,
        "created_at": attempt.created_at,
    }


def _attempt_subscription(
    db: Session, attempt: SubscriptionCheckoutAttempt
) -> UserSubscription | None:
    links = []
    if attempt.stripe_subscription_id:
        links.append(UserSubscription.stripe_subscription_id == attempt.stripe_subscription_id)
    if attempt.checkout_session_id:
        # A paid invoice can be processed before the checkout event links the subscription.
        links.append(UserSubscription.checkout_session_id == attempt.checkout_session_id)
    if not links:
        return None
    return (
        db.execute(
            select(UserSubscription).where(
                UserSubscription.user_id == attempt.user_id,
                UserSubscription.stripe_account_id == attempt.stripe_account_id,
                or_(*links),
            )
        )
        .scalars()
        .first()
    )


def _attempt_in_review(db: Session, attempt: SubscriptionCheckoutAttempt) -> bool:
    resources = [
        value for value in (attempt.checkout_session_id, attempt.stripe_subscription_id) if value
    ]
    if not resources:
        return False
    return (
        db.execute(
            select(WebhookEvent.id)
            .where(
                WebhookEvent.stripe_account_id == attempt.stripe_account_id,
                WebhookEvent.related_resource_id.in_(resources),
                WebhookEvent.status == "review",
            )
            .limit(1)
        ).first()
        is not None
    )


def _attempt_state(
    attempt: SubscriptionCheckoutAttempt,
    subscription: UserSubscription | None,
    invoice: SubscriptionInvoiceFulfillment | None,
    in_review: bool,
) -> str:
    if invoice is not None and invoice.status != "processing":
        return invoice.status
    if in_review:
        return "review"
    if attempt.status == "expired":
        return "expired"
    if subscription is None:
        # A completed checkout without a subscription is a declined asynchronous payment.
        return "failed" if attempt.status == "completed" else "pending"
    if subscription.status in {"incomplete_expired", "unpaid", "canceled"}:
        return "failed"
    return "pending" if subscription.status == "incomplete" else "processing"


def cancel_subscription(
    db: Session, settings: Settings, user: User, idempotency_key: str
) -> dict[str, object]:
    db.rollback()
    subscription = (
        db.execute(
            select(UserSubscription)
            .where(
                UserSubscription.user_id == user.id,
                UserSubscription.status.in_(OPEN_SUBSCRIPTION_STATUS),
            )
            .order_by(UserSubscription.updated_at.desc())
        )
        .scalars()
        .first()
    )
    if subscription is None:
        raise ApiProblem("no_subscription", 409, "No Premium subscription is available to cancel.")
    if subscription.cancel_at_period_end:
        return subscription_payload(db, user)
    try:
        gateway: StripeGateway = StripeClient(settings)
        account_id = _account_identity(gateway.account())
        if account_id != subscription.stripe_account_id:
            raise ApiProblem(
                "stripe_account_mismatch", 409, "The subscription belongs to another Sandbox."
            )
        resource = SubscriptionProcessor(db, settings)._retrieve_subscription(
            gateway, subscription.stripe_subscription_id
        )
        if resource.customer_id != subscription.stripe_customer_id:
            raise ApiProblem(
                "subscription_customer_mismatch", 409, "The subscription owner is invalid."
            )
        updated = dict(
            gateway.update_subscription(
                subscription.stripe_subscription_id,
                {"cancel_at_period_end": True},
                idempotency_key,
            )
        )
    except ApiProblem:
        raise
    except (StripeClientError, SubscriptionFinancialReviewError):
        raise ApiProblem(
            "stripe_unavailable", 503, "The subscription could not be updated safely."
        ) from None
    if updated.get("livemode") is not False or updated.get("cancel_at_period_end") is not True:
        raise ApiProblem(
            "subscription_update_invalid", 503, "Stripe returned an invalid subscription state."
        )
    db.rollback()
    with db.begin():
        stored = db.execute(
            select(UserSubscription).where(UserSubscription.id == subscription.id).with_for_update()
        ).scalar_one()
        stored.cancel_at_period_end = True
        stored.cancel_at = _timestamp_datetime(updated.get("cancel_at"))
        stored.cancellation_idempotency_key = idempotency_key
    return subscription_payload(db, user)


def _subscription_fingerprint() -> str:
    return hashlib.sha256(PREMIUM_SKU.encode("utf-8")).hexdigest()


def _validate_subscription_session(
    session: Mapping[str, Any],
    attempt: SubscriptionCheckoutAttempt,
    customer_id: str,
    expected_status: str | None,
    allow_expired: bool = False,
) -> str:
    session_id = _resource_id(session)
    metadata = session.get("metadata")
    if (
        not session_id
        or not session_id.startswith("cs_test_")
        or session.get("object") != "checkout.session"
        or session.get("livemode") is not False
        or session.get("mode") != "subscription"
        or session.get("client_reference_id") != str(attempt.id)
        or not isinstance(metadata, Mapping)
        or metadata.get("nexusai_subscription_attempt_id") != str(attempt.id)
        or _resource_id(session.get("customer")) != customer_id
    ):
        raise ApiProblem(
            "subscription_checkout_mismatch", 409, "The Premium Checkout Session is invalid."
        )
    if expected_status and session.get("status") != expected_status:
        if expected_status == "open" and session.get("status") == "expired":
            raise ApiProblem("checkout_expired", 409, "The Premium Checkout Session expired.")
        raise ApiProblem(
            "subscription_checkout_mismatch", 409, "The Premium Checkout Session is invalid."
        )
    if session.get("status") == "expired" and not allow_expired:
        raise ApiProblem("checkout_expired", 409, "The Premium Checkout Session expired.")
    if expected_status == "open" and session.get("payment_status") not in {None, "unpaid"}:
        raise ApiProblem(
            "subscription_checkout_mismatch", 409, "The Premium Checkout Session is settled."
        )
    url = session.get("url")
    if not url and session.get("status") in {"complete", "expired"}:
        # Stripe only serves the payment address while the session is open.
        return ""
    if not isinstance(url, str):
        raise ApiProblem("checkout_url_invalid", 503, "Stripe returned no Checkout URL.")
    try:
        parsed = urlparse(url)
        port = parsed.port
    except ValueError:
        parsed = None
        port = None
    if (
        parsed is None
        or parsed.scheme != "https"
        or parsed.hostname != "checkout.stripe.com"
        or parsed.username
        or parsed.password
        or port is not None
        or not parsed.path
    ):
        raise ApiProblem("checkout_url_invalid", 503, "Stripe returned an invalid Checkout URL.")
    return url


def _validate_premium_price(
    price: Mapping[str, Any], mapping: StripeCatalogueMapping | None, product: Product | None
) -> None:
    recurring = price.get("recurring")
    expected_product_id = mapping.stripe_product_id if mapping is not None else None
    if (
        price.get("object") != "price"
        or price.get("active") is not True
        or price.get("unit_amount") != 1999
        or str(price.get("currency", "")).lower() != "eur"
        or price.get("type") != "recurring"
        or not isinstance(recurring, Mapping)
        or recurring.get("interval") != "month"
        or recurring.get("interval_count") != 1
        or (expected_product_id is not None and price.get("product") != expected_product_id)
        or (
            product is not None
            and mapping is not None
            and price.get("product") != mapping.stripe_product_id
        )
        or price.get("livemode") is not False
    ):
        raise SubscriptionFinancialReviewError("premium_price_invalid")


def _validate_sandbox_resource(resource: Mapping[str, Any], kind: str) -> None:
    if resource.get("livemode") is not False:
        raise SubscriptionFinancialReviewError(f"live_{kind}_resource")


def _subscription_item(resource: Mapping[str, Any]) -> Mapping[str, Any] | None:
    items = resource.get("items")
    if not isinstance(items, Mapping) or not isinstance(items.get("data"), list):
        return None
    data = items["data"]
    if len(data) != 1 or not isinstance(data[0], Mapping):
        return None
    return data[0]


def _subscription_price(resource: Mapping[str, Any]) -> Mapping[str, Any] | str | None:
    item = _subscription_item(resource)
    return item.get("price") if item is not None else None


def _payment_reference(invoice: Mapping[str, Any]) -> tuple[str | None, str | None]:
    payment_intent_id = _resource_id(invoice.get("payment_intent"))
    payments = invoice.get("payments")
    invoice_payment_id: str | None = None
    if isinstance(payments, Mapping) and isinstance(payments.get("data"), list):
        for record in payments["data"]:
            if not isinstance(record, Mapping):
                continue
            invoice_payment_id = _resource_id(record)
            payment = record.get("payment")
            if isinstance(payment, Mapping):
                candidate = payment.get("payment_intent")
                payment_intent_id = _resource_id(candidate) or payment_intent_id
            if payment_intent_id:
                break
    return payment_intent_id, invoice_payment_id


def _resource_id(value: Any) -> str | None:
    if isinstance(value, str) and value:
        return value
    if isinstance(value, Mapping) and isinstance(value.get("id"), str) and value["id"]:
        return value["id"]
    return None


def _timestamp_datetime(value: Any) -> datetime | None:
    if isinstance(value, int | float):
        return datetime.fromtimestamp(value, UTC)
    return None


def _isoformat(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None
