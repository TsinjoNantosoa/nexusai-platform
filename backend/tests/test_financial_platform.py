from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from app.billing.financial_audit import inspect_finances
from app.billing.portal import create_portal
from app.core.config import Settings
from app.core.errors import ApiProblem
from app.db.models import (
    StripeCustomerMapping,
    SubscriptionInvoiceFulfillment,
    User,
    UserSubscription,
    Wallet,
    utcnow,
)
from app.db.session import build_session_factory
from sqlalchemy import select

ACCOUNT_ID = "acct_test_financial_platform"
CUSTOMER_ID = "cus_test_financial_platform"


def settings(test_database_url: str, enabled: bool = True) -> Settings:
    return Settings(
        database_url=test_database_url,
        stripe_enabled=enabled,
        stripe_secret_key="rkcs_test_financial_platform",
        stripe_webhook_secret="whsec_test_financial_platform",
        stripe_account_id=ACCOUNT_ID,
    )


def create_customer_owner(db_engine):
    factory = build_session_factory(db_engine)
    with factory.begin() as session:
        user = User(
            email=f"portal-{uuid4()}@example.test",
            password_hash="not-used",
            age_confirmed=True,
            terms_accepted=True,
        )
        session.add(user)
        session.flush()
        session.add(
            StripeCustomerMapping(
                user_id=user.id,
                stripe_account_id=ACCOUNT_ID,
                stripe_customer_id=CUSTOMER_ID,
                creation_status="ready",
                creation_idempotency_key=f"customer-{user.id}",
            )
        )
        return user.id


class PortalGateway:
    def __init__(self, url: str = "https://billing.stripe.com/session/test"):
        self.url = url
        self.params = None

    def account(self):
        return {"id": ACCOUNT_ID, "object": "account", "livemode": False}

    def retrieve_customer(self, customer_id: str):
        return {"id": customer_id, "object": "customer", "livemode": False}

    def create_portal_session(self, params):
        self.params = params
        return {
            "id": "bps_test_financial_platform",
            "object": "billing_portal.session",
            "customer": CUSTOMER_ID,
            "livemode": False,
            "url": self.url,
        }


def test_customer_portal_uses_server_customer_and_safe_return_url(
    monkeypatch, test_database_url: str, clean_database, db_engine
):
    user_id = create_customer_owner(db_engine)
    gateway = PortalGateway()
    monkeypatch.setattr("app.billing.portal.StripeClient", lambda _settings: gateway)
    factory = build_session_factory(db_engine)
    with factory() as session:
        user = session.get(User, user_id)
        assert user is not None
        assert create_portal(session, settings(test_database_url), user).startswith(
            "https://billing.stripe.com/"
        )
    assert gateway.params == {
        "customer": CUSTOMER_ID,
        "return_url": "http://localhost:5173/pricing",
    }


def test_customer_portal_rejects_invalid_url(
    monkeypatch, test_database_url: str, clean_database, db_engine
):
    user_id = create_customer_owner(db_engine)
    gateway = PortalGateway("https://evil.example/redirect")
    monkeypatch.setattr("app.billing.portal.StripeClient", lambda _settings: gateway)
    factory = build_session_factory(db_engine)
    with factory() as session:
        user = session.get(User, user_id)
        assert user is not None
        with pytest.raises(ApiProblem, match="portal_url_invalid"):
            create_portal(session, settings(test_database_url), user)


def test_customer_portal_rejects_unverifiable_account_mode(
    monkeypatch, test_database_url: str, clean_database, db_engine
):
    user_id = create_customer_owner(db_engine)
    gateway = PortalGateway()
    gateway.account = lambda: {"id": ACCOUNT_ID, "object": "account"}
    monkeypatch.setattr("app.billing.portal.StripeClient", lambda _settings: gateway)
    factory = build_session_factory(db_engine)
    with factory() as session:
        user = session.get(User, user_id)
        assert user is not None
        with pytest.raises(ApiProblem, match="stripe_resource_invalid"):
            create_portal(session, settings(test_database_url), user)


def test_financial_audit_is_read_only_and_detects_wallet_mismatch(
    test_database_url: str, clean_database, db_engine
):
    factory = build_session_factory(db_engine)
    with factory.begin() as session:
        user = User(
            email=f"audit-{uuid4()}@example.test",
            password_hash="not-used",
            age_confirmed=True,
            terms_accepted=True,
        )
        session.add(user)
        session.flush()
        session.add(Wallet(user_id=user.id, balance=7))
    with factory() as session:
        report = inspect_finances(session, settings(test_database_url, enabled=False))
    assert report["anomalies"] == 1
    assert report["categories"] == {"wallet_ledger_mismatch": 1}
    with factory() as session:
        wallet = session.scalar(select(Wallet))
        assert wallet is not None
        assert wallet.balance == 7


def test_financial_audit_detects_abandoned_invoice_without_repair(
    test_database_url: str, clean_database, db_engine
):
    factory = build_session_factory(db_engine)
    with factory.begin() as session:
        user = User(
            email=f"invoice-audit-{uuid4()}@example.test",
            password_hash="not-used",
            age_confirmed=True,
            terms_accepted=True,
        )
        session.add(user)
        session.flush()
        subscription = UserSubscription(
            user_id=user.id,
            stripe_account_id=ACCOUNT_ID,
            stripe_customer_id=CUSTOMER_ID,
            stripe_subscription_id="sub_audit_financial_platform",
            stripe_item_id="si_audit_financial_platform",
            stripe_product_id="prod_audit_financial_platform",
            stripe_price_id="price_audit_financial_platform",
            status="active",
            current_period_start=datetime(2026, 12, 1, tzinfo=UTC),
            current_period_end=datetime(2027, 1, 1, tzinfo=UTC),
        )
        session.add(subscription)
        session.flush()
        session.add(
            StripeCustomerMapping(
                user_id=user.id,
                stripe_account_id=ACCOUNT_ID,
                stripe_customer_id=CUSTOMER_ID,
                creation_status="ready",
                creation_idempotency_key=f"customer-{user.id}",
            )
        )
        invoice = SubscriptionInvoiceFulfillment(
            user_id=user.id,
            subscription_id=subscription.id,
            stripe_account_id=ACCOUNT_ID,
            stripe_invoice_id="in_audit_financial_platform",
            stripe_subscription_id=subscription.stripe_subscription_id,
            stripe_payment_intent_id="pi_audit_financial_platform",
            period_start=datetime(2026, 12, 1, tzinfo=UTC),
            period_end=datetime(2027, 1, 1, tzinfo=UTC),
            amount_cents=1999,
            currency="EUR",
            gems=1500,
            status="processing",
        )
        session.add(invoice)
        session.flush()
        invoice.updated_at = utcnow() - timedelta(hours=1)

    with factory() as session:
        report = inspect_finances(session, settings(test_database_url, enabled=False))
    assert report["categories"] == {"invoice_abandoned": 1}
    with factory() as session:
        stored = session.scalar(select(SubscriptionInvoiceFulfillment))
        assert stored is not None
        assert stored.status == "processing"
