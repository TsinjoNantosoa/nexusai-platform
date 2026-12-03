from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from datetime import timedelta

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.models import (
    Order,
    StripeCustomerMapping,
    SubscriptionInvoiceFulfillment,
    UserSubscription,
    Wallet,
    WalletEntry,
    WebhookEvent,
    utcnow,
)
from app.db.session import build_engine, build_session_factory


def _technical_id(value: object) -> str:
    return hashlib.sha256(str(value).encode()).hexdigest()[:16]


def inspect_finances(session: Session, settings: Settings) -> dict[str, object]:
    session.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
    wallets = list(session.scalars(select(Wallet)))
    entries = list(session.scalars(select(WalletEntry)))
    orders = list(session.scalars(select(Order)))
    subscriptions = list(session.scalars(select(UserSubscription)))
    invoices = list(session.scalars(select(SubscriptionInvoiceFulfillment)))
    customers = list(session.scalars(select(StripeCustomerMapping)))
    events = list(session.scalars(select(WebhookEvent)))
    findings: list[dict[str, str]] = []

    def add_finding(category: str, entity: object, severity: str = "error") -> None:
        findings.append(
            {"category": category, "severity": severity, "entity": _technical_id(entity)}
        )

    entries_by_reference: dict[str, list[WalletEntry]] = defaultdict(list)
    amounts_by_wallet: Counter[object] = Counter()
    for entry in entries:
        entries_by_reference[entry.reference].append(entry)
        amounts_by_wallet[entry.wallet_id] += entry.amount
    wallets_by_user = {wallet.user_id: wallet for wallet in wallets}
    subscriptions_by_id = {subscription.id: subscription for subscription in subscriptions}
    customer_owners = {
        (row.stripe_account_id, row.stripe_customer_id): row.user_id
        for row in customers
        if row.creation_status == "ready" and row.stripe_customer_id
    }
    expected_references: set[str] = set()

    def validate_credit(
        reference: str, user_id: object, amount: int, entry_type: str, entity: object
    ) -> None:
        expected_references.add(reference)
        wallet = wallets_by_user.get(user_id)
        matches = entries_by_reference.get(reference, [])
        if (
            wallet is None
            or len(matches) != 1
            or any(
                entry.wallet_id != wallet.id
                or entry.amount != amount
                or entry.entry_type != entry_type
                for entry in matches
            )
        ):
            add_finding("credit_mismatch", entity)

    for wallet in wallets:
        if wallet.balance != amounts_by_wallet[wallet.id] or wallet.balance < 0:
            add_finding("wallet_ledger_mismatch", wallet)
    for _reference, matches in entries_by_reference.items():
        if len(matches) > 1:
            add_finding("duplicate_wallet_reference", matches[0])

    for order in orders:
        if order.status == "paid" and order.fulfillment_status != "fulfilled":
            add_finding("paid_order_unfulfilled", order)
        if order.fulfillment_status == "fulfilled":
            if order.status != "paid" or order.payment_status != "paid":
                add_finding("fulfilled_order_unpaid", order)
            if not order.payment_intent_id:
                add_finding("fulfilled_order_without_payment", order)
            else:
                validate_credit(
                    f"stripe_purchase:{order.stripe_account_id}:{order.payment_intent_id}",
                    order.user_id,
                    order.gems,
                    "purchase",
                    order,
                )
        if order.status == "pending" and order.created_at < utcnow() - timedelta(days=1):
            add_finding("old_pending_order", order, "warning")

    invoice_counts = Counter(
        (invoice.stripe_account_id, invoice.stripe_invoice_id) for invoice in invoices
    )
    payment_intent_counts = Counter(
        (invoice.stripe_account_id, invoice.stripe_payment_intent_id)
        for invoice in invoices
        if invoice.stripe_payment_intent_id
    )
    period_counts = Counter(
        (
            invoice.stripe_account_id,
            invoice.stripe_subscription_id,
            invoice.period_start,
            invoice.period_end,
        )
        for invoice in invoices
    )
    for invoice in invoices:
        subscription = subscriptions_by_id.get(invoice.subscription_id)
        if subscription is None or (
            subscription.user_id != invoice.user_id
            or subscription.stripe_account_id != invoice.stripe_account_id
            or subscription.stripe_subscription_id != invoice.stripe_subscription_id
        ):
            add_finding("invoice_subscription_mismatch", invoice)
        if invoice_counts[(invoice.stripe_account_id, invoice.stripe_invoice_id)] > 1:
            add_finding("duplicate_invoice", invoice)
        if (
            invoice.stripe_payment_intent_id
            and payment_intent_counts[
                (invoice.stripe_account_id, invoice.stripe_payment_intent_id)
            ]
            > 1
        ):
            add_finding("duplicate_invoice_payment", invoice)
        if (
            period_counts[
                (
                    invoice.stripe_account_id,
                    invoice.stripe_subscription_id,
                    invoice.period_start,
                    invoice.period_end,
                )
            ]
            > 1
        ):
            add_finding("duplicate_subscription_period", invoice)
        if invoice.status == "fulfilled":
            if (
                invoice.amount_cents != 1999
                or invoice.currency.upper() != "EUR"
                or invoice.gems != 1500
                or not invoice.stripe_payment_intent_id
            ):
                add_finding("invoice_financial_mismatch", invoice)
            validate_credit(
                f"stripe_subscription_invoice:{invoice.stripe_account_id}:{invoice.stripe_invoice_id}",
                invoice.user_id,
                invoice.gems,
                "subscription",
                invoice,
            )
        elif invoice.status == "processing":
            category = (
                "invoice_abandoned"
                if invoice.updated_at < utcnow()
                - timedelta(seconds=settings.stripe_webhook_processing_timeout_seconds)
                else "invoice_processing"
            )
            add_finding(category, invoice, "warning")
        else:
            add_finding(f"invoice_{invoice.status}", invoice, "warning")

    for subscription in subscriptions:
        owner = customer_owners.get(
            (subscription.stripe_account_id, subscription.stripe_customer_id)
        )
        if owner != subscription.user_id:
            add_finding("subscription_customer_mismatch", subscription)

    for entry in entries:
        if (
            entry.entry_type in {"purchase", "subscription"}
            and entry.reference not in expected_references
        ):
            add_finding("unmatched_financial_credit", entry)
    for event in events:
        if event.status in {"review", "failed"}:
            add_finding(f"webhook_{event.status}", event, "warning")
        elif event.status == "processing" and (
            event.processing_at is None
            or event.processing_at
            < utcnow() - timedelta(seconds=settings.stripe_webhook_processing_timeout_seconds)
        ):
            add_finding("webhook_abandoned", event, "warning")
        elif event.status in {"received", "retry"} and event.received_at < utcnow() - timedelta(
            days=1
        ):
            add_finding("webhook_blocked", event, "warning")

    session.rollback()
    return {
        "checked": {
            "wallets": len(wallets),
            "entries": len(entries),
            "orders": len(orders),
            "subscriptions": len(subscriptions),
            "invoices": len(invoices),
            "webhook_events": len(events),
        },
        "anomalies": len(findings),
        "categories": dict(Counter(finding["category"] for finding in findings)),
        "findings": findings,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run read-only financial diagnostics.")
    parser.parse_args()
    settings = get_settings()
    engine = build_engine(settings)
    try:
        with build_session_factory(engine)() as session:
            report = inspect_finances(session, settings)
        print(json.dumps(report, sort_keys=True))
        raise SystemExit(2 if report["anomalies"] else 0)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
