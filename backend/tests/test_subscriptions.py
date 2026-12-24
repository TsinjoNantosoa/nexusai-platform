from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlparse
from uuid import UUID, uuid4

import pytest
from app.billing.fulfillment import WebhookProcessor
from app.core.config import Settings
from app.db.models import (
    Product,
    StripeCatalogueMapping,
    StripeCustomerMapping,
    SubscriptionCheckoutAttempt,
    SubscriptionInvoiceFulfillment,
    User,
    UserSubscription,
    Wallet,
    WalletEntry,
    WebhookEvent,
)
from app.db.session import build_session_factory
from app.main import create_app
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.engine import Engine

ACCOUNT_ID = "acct_test_nexusai"
CUSTOMER_ID = "cus_test_subscription"
PRODUCT_ID = "prod_test_premium"
PRICE_ID = "price_test_premium"
SUBSCRIPTION_ID = "sub_test_premium"
ITEM_ID = "si_test_premium"
INVOICE_ID = "in_test_premium"
PAYMENT_INTENT_ID = "pi_test_premium"


class SubscriptionGateway:
    sessions: dict[str, dict[str, object]] = {}
    calls: list[tuple[str, object]] = []

    def account(self):
        return {"id": ACCOUNT_ID, "object": "account", "livemode": False}

    def retrieve_product(self, product_id: str):
        return {"id": product_id, "object": "product", "active": True, "livemode": False}

    def retrieve_price(self, price_id: str):
        self.calls.append(("retrieve_price", price_id))
        return {
            "id": price_id,
            "object": "price",
            "active": True,
            "currency": "eur",
            "livemode": False,
            "product": PRODUCT_ID,
            "type": "recurring",
            "unit_amount": 1999,
            "recurring": {"interval": "month", "interval_count": 1},
        }

    def create_customer(self, _params, idempotency_key: str):
        self.calls.append(("create_customer", idempotency_key))
        return {"id": CUSTOMER_ID, "object": "customer", "livemode": False}

    def retrieve_customer(self, customer_id: str):
        return {"id": customer_id, "object": "customer", "livemode": False}

    def create_checkout_session(self, params, idempotency_key: str):
        self.calls.append(("create_session", params))
        session_id = "cs_test_premium"
        session = {
            "id": session_id,
            "object": "checkout.session",
            "client_reference_id": params["client_reference_id"],
            "customer": CUSTOMER_ID,
            "expires_at": params["expires_at"],
            "livemode": False,
            "metadata": params["metadata"],
            "mode": "subscription",
            "payment_status": "unpaid",
            "status": "open",
            "subscription": None,
            "url": "https://checkout.stripe.com/c/pay/cs_test_premium",
        }
        self.sessions[session_id] = session
        return session

    def retrieve_checkout_session(self, session_id: str):
        return self.sessions[session_id]

    def retrieve_subscription(self, _subscription_id: str):
        return subscription_resource()

    def update_subscription(self, _subscription_id: str, _params, _idempotency_key: str):
        self.calls.append(("update_subscription", _idempotency_key))
        resource = subscription_resource()
        resource["cancel_at_period_end"] = True
        return resource

    def retrieve_invoice(self, _invoice_id: str):
        return invoice_resource()

    def list_invoice_line_items(self, _invoice_id: str):
        return iter([invoice_line()])

    def retrieve_invoice_payment(self, _payment_id: str):
        return {
            "id": "inpay_test_premium",
            "object": "invoice_payment",
            "invoice": INVOICE_ID,
            "livemode": False,
            "status": "paid",
        }

    def retrieve_payment_intent(self, _payment_intent_id: str):
        return {
            "id": PAYMENT_INTENT_ID,
            "object": "payment_intent",
            "amount": 1999,
            "amount_received": 1999,
            "currency": "eur",
            "customer": CUSTOMER_ID,
            "invoice": INVOICE_ID,
            "livemode": False,
            "status": "succeeded",
        }


class FakeSubscriptionClient:
    gateway = SubscriptionGateway()

    def __new__(cls, _settings: Settings):
        return cls.gateway


def subscription_settings(test_database_url: str) -> Settings:
    return Settings(
        database_url=test_database_url,
        stripe_enabled=True,
        stripe_secret_key="rkcs_test_placeholder",
        stripe_webhook_secret="whsec_test_subscription",
        stripe_account_id=ACCOUNT_ID,
    )


def csrf_headers(client: TestClient) -> dict[str, str]:
    response = client.get("/api/v1/auth/csrf")
    return {"X-CSRF-Token": response.json()["csrf_token"]}


def register(client: TestClient, email: str) -> None:
    response = client.post(
        "/api/v1/auth/register",
        headers=csrf_headers(client),
        json={
            "email": email,
            "password": "CorrectHorseBatteryStaple!123",
            "age_confirmed": True,
            "terms_accepted": True,
        },
    )
    assert response.status_code == 201


def map_premium(db_engine: Engine) -> None:
    factory = build_session_factory(db_engine)
    with factory.begin() as session:
        product = session.execute(select(Product).where(Product.sku == "premium")).scalar_one()
        session.add(
            StripeCatalogueMapping(
                product_id=product.id,
                stripe_account_id=ACCOUNT_ID,
                stripe_product_id=PRODUCT_ID,
                stripe_price_id=PRICE_ID,
                catalogue_version="nexusai-2026-11-18-v1",
            )
        )


def create_subscription_owner(db_engine: Engine) -> UUID:
    factory = build_session_factory(db_engine)
    with factory.begin() as session:
        user = User(
            email=f"premium-{uuid4()}@example.test",
            password_hash="not-used",
            age_confirmed=True,
            terms_accepted=True,
        )
        session.add(user)
        session.flush()
        wallet = Wallet(user_id=user.id, balance=20)
        session.add(wallet)
        session.flush()
        session.add(
            WalletEntry(
                wallet_id=wallet.id,
                amount=20,
                entry_type="welcome",
                reference=f"welcome:{user.id}",
                metadata_json={"reason": "registration_bonus"},
            )
        )
        session.add(
            StripeCustomerMapping(
                user_id=user.id,
                stripe_account_id=ACCOUNT_ID,
                stripe_customer_id=CUSTOMER_ID,
                creation_status="ready",
                creation_idempotency_key=f"customer-{user.id}",
            )
        )
        session.add(
            UserSubscription(
                user_id=user.id,
                stripe_account_id=ACCOUNT_ID,
                stripe_customer_id=CUSTOMER_ID,
                stripe_subscription_id=SUBSCRIPTION_ID,
                stripe_item_id=ITEM_ID,
                stripe_product_id=PRODUCT_ID,
                stripe_price_id=PRICE_ID,
                status="active",
                current_period_start=datetime(2026, 12, 1, tzinfo=UTC),
                current_period_end=datetime(2027, 1, 1, tzinfo=UTC),
                cancel_at_period_end=False,
            )
        )
        return user.id


def subscription_resource() -> dict[str, object]:
    return {
        "id": SUBSCRIPTION_ID,
        "object": "subscription",
        "cancel_at": None,
        "cancel_at_period_end": False,
        "current_period_end": 1798761600,
        "current_period_start": 1796083200,
        "customer": CUSTOMER_ID,
        "items": {
            "data": [
                {
                    "id": ITEM_ID,
                    "object": "subscription_item",
                    "price": {
                        "id": PRICE_ID,
                        "object": "price",
                        "product": PRODUCT_ID,
                    },
                    "quantity": 1,
                }
            ]
        },
        "livemode": False,
        "status": "active",
    }


def invoice_line() -> dict[str, object]:
    return {
        "amount": 1999,
        "amount_excluding_tax": 1999,
        "id": "il_test_premium",
        "object": "line_item",
        "period": {"end": 1798761600, "start": 1796083200},
        "price": {
            "id": PRICE_ID,
            "object": "price",
            "product": PRODUCT_ID,
            "recurring": {"interval": "month", "interval_count": 1},
            "type": "recurring",
            "unit_amount": 1999,
        },
        "proration": False,
        "quantity": 1,
        "subscription_item": ITEM_ID,
        "type": "subscription",
    }


def invoice_resource(*, amount: int = 1999) -> dict[str, object]:
    return {
        "amount_due": amount,
        "amount_paid": amount,
        "amount_remaining": 0,
        "billing_reason": "subscription_cycle",
        "currency": "eur",
        "customer": CUSTOMER_ID,
        "discount": None,
        "livemode": False,
        "object": "invoice",
        "paid": True,
        "paid_out_of_band": False,
        "payment_intent": PAYMENT_INTENT_ID,
        "starting_balance": 0,
        "status": "paid",
        "subscription": SUBSCRIPTION_ID,
        "tax": None,
        "total": amount,
        "total_discount_amounts": [],
        "total_tax_amounts": [],
        "automatic_tax": {"enabled": False},
        "id": INVOICE_ID,
    }


def add_invoice_event(
    db_engine: Engine,
    event_id: str,
    invoice_id: str = INVOICE_ID,
    event_type: str = "invoice.paid",
) -> UUID:
    factory = build_session_factory(db_engine)
    with factory.begin() as session:
        event = WebhookEvent(
            stripe_account_id=ACCOUNT_ID,
            stripe_event_id=event_id,
            event_type=event_type,
            related_resource_id=invoice_id,
            status="processing",
            stripe_event_created_at=1796083200,
        )
        session.add(event)
        session.flush()
        return event.id


def add_subscription_event(
    db_engine: Engine, event_id: str, event_type: str = "customer.subscription.updated"
) -> UUID:
    factory = build_session_factory(db_engine)
    with factory.begin() as session:
        event = WebhookEvent(
            stripe_account_id=ACCOUNT_ID,
            stripe_event_id=event_id,
            event_type=event_type,
            related_resource_id=SUBSCRIPTION_ID,
            status="processing",
            stripe_event_created_at=1796083200,
        )
        session.add(event)
        session.flush()
        return event.id


def test_premium_checkout_uses_subscription_mode_and_is_idempotent(
    monkeypatch, test_database_url: str, clean_database, db_engine: Engine
) -> None:
    map_premium(db_engine)
    gateway = SubscriptionGateway()
    gateway.sessions.clear()
    gateway.calls.clear()
    monkeypatch.setattr("app.billing.subscriptions.StripeClient", lambda _settings: gateway)
    with TestClient(create_app(subscription_settings(test_database_url))) as client:
        register(client, "premium-checkout@example.test")
        headers = {**csrf_headers(client), "Idempotency-Key": "premium-checkout-key"}
        first = client.post("/api/v1/billing/subscription/checkout", headers=headers)
        duplicate = client.post("/api/v1/billing/subscription/checkout", headers=headers)
    assert first.status_code == duplicate.status_code == 200
    assert first.json()["checkout_url"].startswith("https://checkout.stripe.com/")
    assert first.json() == duplicate.json()
    params = next(value for name, value in gateway.calls if name == "create_session")
    assert params["mode"] == "subscription"
    assert params["line_items"] == [{"price": PRICE_ID, "quantity": 1}]
    assert params["subscription_data"]["metadata"]["nexusai_sku"] == "premium"
    assert len([name for name, _ in gateway.calls if name == "create_session"]) == 1


def test_paid_invoice_credits_once_and_duplicate_event_is_safe(
    monkeypatch, test_database_url: str, clean_database, db_engine: Engine
) -> None:
    user_id = create_subscription_owner(db_engine)
    settings = subscription_settings(test_database_url)
    gateway = SubscriptionGateway()
    monkeypatch.setattr("app.billing.subscriptions.StripeClient", lambda _settings: gateway)
    first_id = add_invoice_event(db_engine, "evt_invoice_first")
    duplicate_id = add_invoice_event(db_engine, "evt_invoice_duplicate")
    factory = build_session_factory(db_engine)
    with factory() as session:
        processor = WebhookProcessor(session, settings)
        assert processor.process_one(first_id) == "completed"
        assert processor.process_one(duplicate_id) == "completed"
    with factory() as session:
        wallet = session.execute(select(Wallet).where(Wallet.user_id == user_id)).scalar_one()
        entries = list(
            session.execute(select(WalletEntry).where(WalletEntry.wallet_id == wallet.id)).scalars()
        )
        fulfillments = list(session.execute(select(SubscriptionInvoiceFulfillment)).scalars())
    assert wallet.balance == 1520
    assert len([entry for entry in entries if entry.entry_type == "subscription"]) == 1
    assert len(fulfillments) == 1
    assert fulfillments[0].status == "fulfilled"


def test_invalid_paid_invoice_is_reviewed_without_wallet_credit(
    monkeypatch, test_database_url: str, clean_database, db_engine: Engine
) -> None:
    user_id = create_subscription_owner(db_engine)
    settings = subscription_settings(test_database_url)
    gateway = SubscriptionGateway()
    monkeypatch.setattr("app.billing.subscriptions.StripeClient", lambda _settings: gateway)
    first_id = add_invoice_event(db_engine, "evt_invoice_invalid")
    original = gateway.retrieve_invoice
    gateway.retrieve_invoice = lambda _invoice_id: original(_invoice_id) | {
        "total": 0,
        "amount_due": 0,
    }
    factory = build_session_factory(db_engine)
    with factory() as session:
        processor = WebhookProcessor(session, settings)
        assert processor.process_one(first_id) == "review"
    with factory() as session:
        wallet = session.execute(select(Wallet).where(Wallet.user_id == user_id)).scalar_one()
        event = session.execute(select(WebhookEvent)).scalar_one()
        assert wallet.balance == 20
        assert event.status == "review"


@pytest.mark.parametrize("livemode_value", [True, None])
def test_subscription_price_mode_must_be_explicit_sandbox(
    monkeypatch, test_database_url: str, clean_database, db_engine: Engine, livemode_value
) -> None:
    user_id = create_subscription_owner(db_engine)
    gateway = SubscriptionGateway()
    original = gateway.retrieve_price

    def retrieve_price(price_id: str):
        price = original(price_id)
        if livemode_value is None:
            price.pop("livemode")
        else:
            price["livemode"] = livemode_value
        return price

    gateway.retrieve_price = retrieve_price
    monkeypatch.setattr("app.billing.subscriptions.StripeClient", lambda _settings: gateway)
    event_id = add_subscription_event(db_engine, f"evt_subscription_bad_mode_{livemode_value}")
    factory = build_session_factory(db_engine)
    with factory() as session:
        processor = WebhookProcessor(session, subscription_settings(test_database_url))
        assert processor.process_one(event_id) == "review"
    with factory() as session:
        wallet = session.execute(select(Wallet).where(Wallet.user_id == user_id)).scalar_one()
        event = session.execute(select(WebhookEvent)).scalar_one()
        assert wallet.balance == 20
        assert event.status == "review"


def test_proration_invoice_is_reviewed_without_credit(
    monkeypatch, test_database_url: str, clean_database, db_engine: Engine
) -> None:
    user_id = create_subscription_owner(db_engine)
    gateway = SubscriptionGateway()
    gateway.list_invoice_line_items = lambda _invoice_id: iter(
        [invoice_line() | {"proration": True}]
    )
    monkeypatch.setattr("app.billing.subscriptions.StripeClient", lambda _settings: gateway)
    event_id = add_invoice_event(db_engine, "evt_invoice_proration")
    factory = build_session_factory(db_engine)
    with factory() as session:
        processor = WebhookProcessor(session, subscription_settings(test_database_url))
        assert processor.process_one(event_id) == "review"
    with factory() as session:
        wallet = session.execute(select(Wallet).where(Wallet.user_id == user_id)).scalar_one()
        assert wallet.balance == 20


def test_failed_invoice_updates_subscription_without_credit(
    monkeypatch, test_database_url: str, clean_database, db_engine: Engine
) -> None:
    user_id = create_subscription_owner(db_engine)

    class PastDueGateway(SubscriptionGateway):
        def retrieve_subscription(self, _subscription_id: str):
            return subscription_resource() | {"status": "past_due"}

    gateway = PastDueGateway()
    monkeypatch.setattr("app.billing.subscriptions.StripeClient", lambda _settings: gateway)
    event_id = add_invoice_event(
        db_engine, "evt_invoice_failed", event_type="invoice.payment_failed"
    )
    factory = build_session_factory(db_engine)
    with factory() as session:
        processor = WebhookProcessor(session, subscription_settings(test_database_url))
        assert processor.process_one(event_id) == "completed"
    with factory() as session:
        wallet = session.execute(select(Wallet).where(Wallet.user_id == user_id)).scalar_one()
        subscription = session.execute(select(UserSubscription)).scalar_one()
        assert wallet.balance == 20
        assert subscription.status == "past_due"


def test_effective_cancellation_updates_entitlement_without_credit(
    monkeypatch, test_database_url: str, clean_database, db_engine: Engine
) -> None:
    user_id = create_subscription_owner(db_engine)

    class CanceledGateway(SubscriptionGateway):
        def retrieve_subscription(self, _subscription_id: str):
            return subscription_resource() | {"status": "canceled"}

    gateway = CanceledGateway()
    monkeypatch.setattr("app.billing.subscriptions.StripeClient", lambda _settings: gateway)
    event_id = add_subscription_event(
        db_engine, "evt_subscription_deleted", event_type="customer.subscription.deleted"
    )
    factory = build_session_factory(db_engine)
    with factory() as session:
        processor = WebhookProcessor(session, subscription_settings(test_database_url))
        assert processor.process_one(event_id) == "completed"
    with factory() as session:
        wallet = session.execute(select(Wallet).where(Wallet.user_id == user_id)).scalar_one()
        subscription = session.execute(select(UserSubscription)).scalar_one()
        assert wallet.balance == 20
        assert subscription.status == "canceled"


def test_cancellation_is_period_end_and_idempotent(
    monkeypatch, test_database_url: str, clean_database, db_engine: Engine
) -> None:
    gateway = SubscriptionGateway()
    monkeypatch.setattr("app.billing.subscriptions.StripeClient", lambda _settings: gateway)
    with TestClient(create_app(subscription_settings(test_database_url))) as client:
        register(client, "premium-cancel@example.test")
        factory = build_session_factory(db_engine)
        with factory.begin() as session:
            user = session.execute(
                select(User).where(User.email == "premium-cancel@example.test")
            ).scalar_one()
            session.add(
                StripeCustomerMapping(
                    user_id=user.id,
                    stripe_account_id=ACCOUNT_ID,
                    stripe_customer_id=CUSTOMER_ID,
                    creation_status="ready",
                    creation_idempotency_key=f"customer-{user.id}",
                )
            )
            session.add(
                UserSubscription(
                    user_id=user.id,
                    stripe_account_id=ACCOUNT_ID,
                    stripe_customer_id=CUSTOMER_ID,
                    stripe_subscription_id=SUBSCRIPTION_ID,
                    stripe_item_id=ITEM_ID,
                    stripe_product_id=PRODUCT_ID,
                    stripe_price_id=PRICE_ID,
                    status="active",
                    cancel_at_period_end=False,
                )
            )
        headers = {**csrf_headers(client), "Idempotency-Key": "cancel-premium-key"}
        first = client.post("/api/v1/billing/subscription/cancel", headers=headers)
        second = client.post("/api/v1/billing/subscription/cancel", headers=headers)
    assert first.status_code == second.status_code == 200
    assert first.json()["cancelAtPeriodEnd"] is True
    assert second.json()["cancelAtPeriodEnd"] is True
    assert len([name for name, _ in gateway.calls if name == "update_subscription"]) == 1


def test_distinct_paid_renewal_credits_once_and_replay_is_safe(
    monkeypatch, test_database_url: str, clean_database, db_engine: Engine
) -> None:
    user_id = create_subscription_owner(db_engine)

    class RenewalGateway(SubscriptionGateway):
        invoice_id = INVOICE_ID
        payment_intent_id = PAYMENT_INTENT_ID
        period_start = 1796083200
        period_end = 1798761600

        def retrieve_invoice(self, _invoice_id: str):
            return invoice_resource() | {
                "id": self.invoice_id,
                "payment_intent": self.payment_intent_id,
            }

        def list_invoice_line_items(self, _invoice_id: str):
            return iter(
                [invoice_line() | {"period": {"start": self.period_start, "end": self.period_end}}]
            )

        def retrieve_payment_intent(self, _payment_intent_id: str):
            return super().retrieve_payment_intent(_payment_intent_id) | {
                "id": self.payment_intent_id,
                "invoice": self.invoice_id,
            }

    gateway = RenewalGateway()
    monkeypatch.setattr("app.billing.subscriptions.StripeClient", lambda _settings: gateway)
    first_id = add_invoice_event(db_engine, "evt_renewal_first")
    settings = subscription_settings(test_database_url)
    factory = build_session_factory(db_engine)
    with factory() as session:
        processor = WebhookProcessor(session, settings)
        assert processor.process_one(first_id) == "completed"
    gateway.invoice_id = "in_test_premium_renewal"
    gateway.payment_intent_id = "pi_test_premium_renewal"
    gateway.period_start = 1798761600
    gateway.period_end = 1801440000
    second_id = add_invoice_event(db_engine, "evt_renewal_second", gateway.invoice_id)
    replay_id = add_invoice_event(db_engine, "evt_renewal_replay", gateway.invoice_id)
    with factory() as session:
        processor = WebhookProcessor(session, settings)
        assert processor.process_one(second_id) == "completed"
        assert processor.process_one(replay_id) == "completed"
    with factory() as session:
        wallet = session.execute(select(Wallet).where(Wallet.user_id == user_id)).scalar_one()
        entries = list(
            session.execute(select(WalletEntry).where(WalletEntry.wallet_id == wallet.id)).scalars()
        )
        fulfillments = list(session.execute(select(SubscriptionInvoiceFulfillment)).scalars())
    assert wallet.balance == 3020
    assert len([entry for entry in entries if entry.entry_type == "subscription"]) == 2
    assert len(fulfillments) == 2


SESSION_ID = "cs_test_premium"


@pytest.fixture
def returning(
    monkeypatch, test_database_url: str, clean_database, db_engine: Engine
) -> Iterator[tuple[TestClient, SubscriptionGateway, str]]:
    """A user back from Stripe, with the attempt named in the return address."""
    map_premium(db_engine)
    gateway = SubscriptionGateway()
    gateway.sessions.clear()
    gateway.calls.clear()
    monkeypatch.setattr("app.billing.subscriptions.StripeClient", lambda _settings: gateway)
    with TestClient(create_app(subscription_settings(test_database_url))) as client:
        register(client, "premium-return@example.test")
        created = client.post(
            "/api/v1/billing/subscription/checkout",
            headers={**csrf_headers(client), "Idempotency-Key": "premium-return"},
        )
        assert created.status_code == 200, created.text
        params = next(value for name, value in gateway.calls if name == "create_session")
        query = parse_qs(urlparse(params["success_url"]).query)
        yield client, gateway, query["subscription_attempt"][0]


def add_webhook(db_engine: Engine, event_id: str, event_type: str, resource_id: str) -> UUID:
    with build_session_factory(db_engine).begin() as session:
        event = WebhookEvent(
            stripe_account_id=ACCOUNT_ID,
            stripe_event_id=event_id,
            event_type=event_type,
            related_resource_id=resource_id,
            status="processing",
            stripe_event_created_at=1796083200,
        )
        session.add(event)
        session.flush()
        return event.id


def process(db_engine: Engine, test_database_url: str, event_id: UUID) -> str:
    with build_session_factory(db_engine)() as session:
        return WebhookProcessor(session, subscription_settings(test_database_url)).process_one(
            event_id
        )


def attempt_state(client: TestClient, attempt_id: str) -> dict[str, object]:
    response = client.get(f"/api/v1/billing/subscription/attempts/{attempt_id}")
    assert response.status_code == 200, response.text
    return response.json()


def test_subscription_return_is_confirmed_only_by_the_paid_invoice(
    returning, test_database_url: str, db_engine: Engine
) -> None:
    client, gateway, attempt_id = returning
    waiting = attempt_state(client, attempt_id)
    assert (waiting["id"], waiting["status"], waiting["gems"]) == (attempt_id, "pending", 0)

    # Coming back from Stripe proves nothing: only verified webhooks move the state.
    gateway.sessions[SESSION_ID] |= {
        "status": "complete",
        "payment_status": "paid",
        "subscription": SUBSCRIPTION_ID,
        "url": None,
    }
    assert attempt_state(client, attempt_id)["status"] == "pending"

    completed = add_webhook(
        db_engine, "evt_return_completed", "checkout.session.completed", SESSION_ID
    )
    assert process(db_engine, test_database_url, completed) == "completed"
    activated = attempt_state(client, attempt_id)
    assert (activated["status"], activated["gems"]) == ("processing", 0)
    assert client.get("/api/v1/wallet").json()["balance"] == 20
    assert client.get("/api/v1/billing/subscription").json()["checkoutPending"] is False

    invoice = add_invoice_event(db_engine, "evt_return_invoice")
    assert process(db_engine, test_database_url, invoice) == "completed"
    confirmed = attempt_state(client, attempt_id)
    assert (confirmed["status"], confirmed["gems"]) == ("fulfilled", 1500)
    assert client.get("/api/v1/wallet").json()["balance"] == 1520
    assert set(confirmed) == {"id", "status", "gems", "createdAt"}


def test_subscription_attempt_is_visible_to_its_owner_only(returning) -> None:
    client, _gateway, attempt_id = returning
    path = "/api/v1/billing/subscription/attempts/"
    for unknown in (str(uuid4()), "not-an-identifier"):
        missing = client.get(path + unknown)
        assert missing.status_code == 404
        assert missing.json()["code"] == "subscription_attempt_not_found"
    with TestClient(client.app) as other:
        assert other.get(path + attempt_id).status_code == 401
        register(other, "premium-intruder@example.test")
        assert other.get(path + attempt_id).status_code == 404


@pytest.mark.parametrize(
    ("attempt_status", "event_status", "expected"),
    [
        ("expired", None, "expired"),
        ("completed", None, "failed"),
        ("unknown", None, "pending"),
        ("created", "review", "review"),
        ("created", "retry", "pending"),
    ],
)
def test_subscription_attempt_reports_unpaid_outcomes(
    returning,
    db_engine: Engine,
    attempt_status: str,
    event_status: str | None,
    expected: str,
) -> None:
    client, _gateway, attempt_id = returning
    if event_status:
        add_webhook(db_engine, "evt_outcome", "checkout.session.completed", SESSION_ID)
    with build_session_factory(db_engine).begin() as session:
        session.execute(update(SubscriptionCheckoutAttempt).values(status=attempt_status))
        if event_status:
            session.execute(update(WebhookEvent).values(status=event_status))
    state = attempt_state(client, attempt_id)
    assert (state["status"], state["gems"]) == (expected, 0)
