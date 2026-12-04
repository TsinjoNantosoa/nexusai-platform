# Database schema

Migration `0001_initial` creates `users`, `sessions`, `wallets`, `wallet_entries`, `products`, and `audit_logs`. Migration `0002_stripe_catalogue_mappings` adds account-scoped, versioned Stripe product/price mappings. Migration `0003_checkout_orders` adds durable Stripe customer mappings and hosted Checkout orders. Migration `0004_stripe_webhook_inbox` adds the durable Stripe event inbox and review-capable fulfillment states. Migration `0005_stripe_subscriptions` adds Premium subscription state, durable subscription Checkout attempts, invoice fulfillment records, and webhook event timestamps. Migration `0006_ai_conversation_engine` adds published character metadata, owner-scoped conversations, ordered messages, and wallet-backed AI request state.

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
- Characters keep private prompts and model configuration in PostgreSQL while the public API exposes only slug, name, category, and published rows. The migration seeds Atlas, Luna, Nova, and Echo through fixed catalogue rows.
- Conversations are owner-scoped by `user_id`; messages are deleted with their conversation. User input is capped at 2,000 characters by the API and persisted messages are capped at 16,000 characters so bounded provider output is not confused with input limits.
- AI requests have a unique `(user_id, request_key)`, a request fingerprint, immutable debit reference, optional unique refund reference, and a status of `reserved`, `generating`, `completed`, or `refunded`. A partial unique index permits at most one active request per account. Lease expiry enables recovery without replaying a provider call. Their conversation foreign key is `RESTRICT` so financial request history cannot be deleted by a conversation cascade.
- AI request status and wallet debit/refund are updated in short PostgreSQL transactions. The wallet balance remains authoritative and must equal the sum of wallet entries; no client-provided balance or gem amount is accepted.
- Foreign keys use explicit delete behavior; indexes cover sessions, wallet history, and audit chronology.

Phase 4A does not add a second wallet or ledger. It mutates wallets only through the existing `apply_movement` and `refund_movement` services, with a stable `ai:{request_id}` debit reference and a unique `ai_refund:{request_id}` compensation reference. Stripe fulfillment remains governed by the existing Phase 3/3.4 tables and worker.

## Environment topology

- Development uses the `postgres` Compose service, database `nexusai`, role `nexusai`, network `nexusai_phase3_stripe`, and volume `nexusai_phase3_stripe_postgres`.
- Disposable integration tests use the profile-only `postgres-test` service, database `nexusai_test`, role `nexusai_test`, network `nexusai_phase3_stripe_test`, and volume `nexusai_phase3_stripe_test_postgres`.
- Production is not configured in this repository. Its database URL, role, credentials, and recovery controls must be provisioned separately and must never be reused by tests.
- Test fixtures and destructive Alembic paths require explicit test URL, database name, role, disposable authorization, and a declared development URL. They verify the effective database and role before issuing destructive SQL.
- A database name containing `test` is not sufficient isolation. The service, network, volume, identity, and explicit authorization must all match.
