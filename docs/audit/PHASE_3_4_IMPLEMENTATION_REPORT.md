# Phase 3.4 — Secure Stripe Billing Implementation Report

## Decision summary

| Decision | Result |
| --- | --- |
| Local implementation | GO |
| Automated validation | GO |
| Financial integrity in isolated tests | GO |
| Owner Sandbox subscription | NO-GO until owner validation |
| Real recurring renewal | NO-GO; not executed by Codex |
| Push or merge | NO-GO pending owner review |
| Phase 3.5 | NO-GO until owner acceptance and merge |

This report covers the local Phase 3.4 implementation on
`feat/stripe-subscriptions`. It does not claim that an owner Sandbox
subscription, payment, invoice, renewal, or Test Clock has been created.

## Baseline and scope

- Baseline: latest `origin/main` at `ddee3f8f14c8339a612d3af23edbd4fb3efad245`.
- Working tree was clean before implementation.
- No push, merge, deployment, live request, owner payment, owner renewal, or
  catalogue mutation was performed.
- Standard Compose remains Stripe-disabled; only the isolated PostgreSQL test
  service was used for automated validation.

## Implemented controls

### Database and persistence

- Added forward-only Alembic migration `0005_stripe_subscriptions`.
- Added durable `UserSubscription` state, period, cancellation, customer and
  subscription ownership fields.
- Added `SubscriptionCheckoutAttempt` for reservation, idempotency, and
  ambiguous remote outcomes.
- Added `SubscriptionInvoiceFulfillment` with account, invoice, period, and
  payment uniqueness constraints.
- Added the signed event creation timestamp used for stale-event protection.
- No previous migration was modified and no development database was changed.

### Premium Checkout

- The server selects the account-scoped Premium recurring mapping.
- Checkout is hosted, `mode=subscription`, quantity one, EUR 19.99/month,
  with no trial, coupon, promotion, tax, proration, or client-supplied amount.
- Existing Stripe customers are reused through the existing customer service.
- Checkout attempts are reserved before the remote call; unknown outcomes block
  silent session recreation.
- Checkout return and session creation never credit the wallet.

### Webhooks and lifecycle

- Existing raw-body signature verification and durable inbox processing remain
  mandatory for subscription events.
- Supported lifecycle events synchronize local status, period, and cancellation
  state with stale-event protection.
- Expired or failed Checkout states do not fulfill or credit the wallet.
- Ownership, account, Sandbox, and `livemode=false` checks are enforced before
  state mutation.

### Invoice verification and fulfillment

`invoice.paid` is accepted only when the authoritative resources prove all of
the following:

- Sandbox invoice and associated payment resource.
- `paid`, not out-of-band, EUR, total/due/paid exactly 1999 cents, and no
  remaining amount.
- Subscription-create or subscription-cycle billing reason.
- Exactly one monthly Premium line, quantity one, no proration, discount, tax,
  or account credit.
- Invoice, subscription, customer, item, product, and price match the local
  subscription and verified catalogue mapping.
- A succeeded PaymentIntent, or a verified InvoicePayment representation,
  associated with the same invoice and exact amount.

The subscription row, invoice fulfillment row, wallet ledger entry, and inbox
completion are committed atomically. The wallet reference is account- and
invoice-scoped, and duplicate delivery, retry, worker restart, and concurrent
processing cannot create a second `+1500` credit.

Failed and action-required invoices update subscription/invoice state only;
they never credit gems.

### Cancellation and API/frontend

- `POST /api/v1/billing/subscription/checkout` requires authentication, CSRF,
  rate limiting, and a valid idempotency key.
- `POST /api/v1/billing/subscription/cancel` requests Stripe
  `cancel_at_period_end=true`, is idempotent, and does not refund or remove
  wallet credits.
- `GET /api/v1/billing/subscription` exposes only user-owned subscription
  state, dates, cancellation schedule, checkout-pending state, and local
  invoice status.
- React API mode routes Premium to recurring Checkout and exposes period-end
  cancellation. Mock mode remains isolated from API mode.
- Customer Portal, refunds, discounts, tax, trials, plan changes, and
  immediate cancellation remain outside this phase.

## Test Clock preparation

The controlled renewal procedure is documented in
`docs/operations/STRIPE_SUBSCRIPTION_TESTING.md`. It requires a dedicated
owner-approved Sandbox simulation and evidence of one new paid invoice, one
inbox event, one fulfillment, and exactly one additional 1500-gem ledger entry.
Codex did not create, advance, or delete a Test Clock and did not claim a real
renewal.

## Security and residual risks

- Secrets remain server-side and are not included in Git, frontend variables,
  reports, or command arguments.
- The tracked credential-pattern scan found only redacted fake webhook secrets
  in test fixtures; no credential assignment was found.
- `pip-audit` reported no known vulnerabilities for auditable packages; the
  local project package was skipped because it is not published to PyPI.
- `bun audit` reports two moderate transitive findings: `glob` through
  `vite-plugin-pwa/workbox-build`, and `minimatch` through build/lint tooling.
  They are development/build-time filesystem/glob risks, not bundled runtime
  dependencies. A safe non-major remediation was not available from the audit
  result, so no forced major override was applied. Reassess when compatible
  `workbox` and lint-chain releases are available.
- Owner Sandbox delivery, first payment, cancellation, and recurring renewal
  remain human validation gates.

## References

- [Stripe subscription webhooks](https://docs.stripe.com/billing/subscriptions/webhooks)
- [Create a Checkout Session](https://docs.stripe.com/api/checkout/sessions/create)
- [Stripe Invoice object](https://docs.stripe.com/api/invoices/object)
- [Stripe Billing testing](https://docs.stripe.com/billing/testing)
