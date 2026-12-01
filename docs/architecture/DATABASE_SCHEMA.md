# Database schema

Migration `0001_initial` creates `users`, `sessions`, `wallets`, `wallet_entries`, `products`, and `audit_logs`. Migration `0002_stripe_catalogue_mappings` adds account-scoped, versioned Stripe product/price mappings. Migration `0003_checkout_orders` adds durable Stripe customer mappings and hosted Checkout orders. Migration `0004_stripe_webhook_inbox` adds the durable Stripe event inbox and review-capable fulfillment states. Migration `0005_stripe_subscriptions` adds Premium subscription state, durable subscription Checkout attempts, invoice fulfillment records, and webhook event timestamps.

- UUID primary keys and UTC-aware timestamps are used throughout.
- User email is normalized to lowercase and unique.
- A wallet is unique per user and has a database `balance >= 0` constraint.
- Wallet entries contain signed integer movements, a unique business reference, operation type, optional original reference, metadata, and creation time.
- Monetary catalogue values are integer EUR cents: 299, 999, and 1999.
- The free product remains local-only; paid Stripe mappings are unique by account, resource, and catalogue version.
- Stripe customer mappings are unique per user and Sandbox account; ambiguous customer creation is retained as `unknown` and never recreated automatically.
- Orders preserve immutable SKU, amount, currency, gem, account, product, price, customer, and idempotency snapshots. `status`/`payment_status` are separate from `fulfillment_status`.
- Webhook events store only account-scoped identity, event type/resource ID, lifecycle timestamps, bounded retry state, and sanitized error codes; raw Stripe payloads are not persisted.
- Webhook event uniqueness is scoped to the Stripe account. Queue claims use PostgreSQL row locks and abandoned processing claims are recoverable.
- Fulfillment states are `pending`, `processing`, `fulfilled`, `review`, and `failed`; review states never credit the wallet.
- Checkout sessions and payment intents are unique within their Stripe account. Order creation commits before Stripe mutations; an uncertain external result is retained for recovery.
- Premium subscriptions are unique per user and account while open, with terminal `canceled` and `incomplete_expired` history retained. Subscription identity stores the account, customer, subscription, item, product, price, state, billing period, paid-through date, and cancellation schedule.
- Premium invoice fulfillment is unique by account/invoice, account/subscription/eligible period, and payment identity. Only an exact paid EUR 19.99 monthly invoice can create one immutable `subscription` ledger entry of 1500 gems.
- Subscription Checkout attempts persist idempotency, account/customer/price ownership, session state, expiration, and the eventual subscription identity. Unknown external outcomes block automatic recreation.
- Foreign keys use explicit delete behavior; indexes cover sessions, wallet history, and audit chronology.

Refund, conversation, and AI request tables are not created until their approved contracts are implemented. Phase 3.4 mutates wallets only through verified, idempotent one-time Starter/Plus fulfillment or verified Premium invoice fulfillment.

## Environment topology

- Development uses the `postgres` Compose service, database `nexusai`, role `nexusai`, network `nexusai_phase3_stripe`, and volume `nexusai_phase3_stripe_postgres`.
- Disposable integration tests use the profile-only `postgres-test` service, database `nexusai_test`, role `nexusai_test`, network `nexusai_phase3_stripe_test`, and volume `nexusai_phase3_stripe_test_postgres`.
- Production is not configured in this repository. Its database URL, role, credentials, and recovery controls must be provisioned separately and must never be reused by tests.
- Test fixtures and destructive Alembic paths require explicit test URL, database name, role, disposable authorization, and a declared development URL. They verify the effective database and role before issuing destructive SQL.
- A database name containing `test` is not sufficient isolation. The service, network, volume, identity, and explicit authorization must all match.
