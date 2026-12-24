# Stripe Premium subscriptions

Phase 3.4 adds one recurring plan without changing Starter or Plus:

| SKU | Mode | Price | Fulfillment |
| --- | --- | --- | --- |
| `premium` | Stripe Checkout `subscription` | EUR 19.99/month | 1500 gems per eligible paid monthly invoice |

The authoritative catalogue mapping remains account-scoped and versioned. The
frontend never supplies the amount, price, customer, subscription, or gem
quantity.

## Checkout

`POST /api/v1/billing/subscription/checkout` requires an authenticated user,
CSRF, a printable `Idempotency-Key`, a configured Sandbox, and a verified
Premium mapping. It reuses the existing account-scoped Stripe customer and
persists a `SubscriptionCheckoutAttempt` before calling Stripe. The Checkout
Session uses:

- `mode=subscription`;
- one server-selected recurring Premium price with `quantity=1`;
- no trial, coupon, promotion, tax, proration, or customer portal;
- internal attempt metadata and a safe success/cancel URL;
- a durable idempotency key and an account/customer ownership binding.

Checkout creation or the browser return never credits the wallet. Unknown
Stripe outcomes remain blocked for recovery instead of silently creating a
second session.

## State model

The local subscription mirrors authoritative Stripe states:
`incomplete`, `incomplete_expired`, `trialing`, `active`, `past_due`, `unpaid`,
`paused`, and `canceled`. Local open-state uniqueness prevents two active or
pending Premium subscriptions for one user and Sandbox account. Stale webhook
timestamps do not overwrite a newer local subscription state or paid-through
date.

`POST /api/v1/billing/subscription/cancel` requests official Stripe
`cancel_at_period_end=true`. It never refunds, deletes, or withdraws gems. The
cancel flag and effective date are synchronized from Stripe; the existing
wallet remains available after cancellation.

## Invoice fulfillment

The worker processes `invoice.paid` only after retrieving authoritative
resources. It requires all of the following:

1. Sandbox resources and the configured Stripe account.
2. Invoice status `paid`, `paid=true`, `paid_out_of_band=false`, EUR currency,
   amount due/paid/total exactly 1999 cents, and no remaining balance.
3. Billing reason `subscription_create` or `subscription_cycle`.
4. Exactly one subscription line, quantity one, Premium monthly price, no
   proration, discount, tax, or account credit, and a valid line period.
5. The invoice subscription, customer, item, product, and price match the
   durable local subscription.
6. A succeeded Sandbox PaymentIntent associated with the invoice, or a
   verified InvoicePayment when the pinned SDK/API representation uses that
   object.

The invoice fulfillment row and the `+1500` ledger movement are committed in
one PostgreSQL transaction while the subscription and wallet are locked. Unique
invoice, subscription-period, payment, and wallet references make duplicate
events, retries, concurrent workers, and restarts harmless. Failed or
authentication-required invoices update status only and never credit gems.

## API response

`GET /api/v1/billing/subscription` exposes only user-owned status, period,
paid-through date, cancellation schedule, checkout-pending state, and the
latest local invoice status. It does not expose Stripe secrets or unnecessary
financial identifiers.

`GET /api/v1/billing/subscription/attempts/{id}` gives the return page the state
of the Checkout named by `subscription_attempt`. It reads local records written
by verified webhooks and never calls Stripe: `fulfilled` requires the credited
first invoice, and another user receives 404.

A completed Checkout Session no longer has a payment URL. The worker therefore
requires a valid URL only while the session is open.

## External references

- [Stripe subscriptions webhooks](https://docs.stripe.com/billing/subscriptions/webhooks)
- [Create a Checkout Session](https://docs.stripe.com/api/checkout/sessions/create)
- [Invoice object](https://docs.stripe.com/api/invoices/object)
- [Billing testing and simulations](https://docs.stripe.com/billing/testing)

Customer Portal, refunds, discounts, tax, trials, plan changes, and production
payments remain outside this phase.
