# AI wallet integration

AI chat uses the existing wallet ledger; it does not introduce a second
balance, credit API, or financial table. The configured Phase 4A price is two
gems per message.

## Invariants

For every completed or refunded request:

- one unique debit reference `ai:{request_id}` exists;
- a completed request has no compensation entry;
- a refunded request has at most one unique `ai_refund:{request_id}` entry;
- `wallet.balance` equals the sum of all wallet entry amounts and never falls
  below zero.

Reservation and debit happen in one database transaction. Final assistant
persistence and request completion happen in a separate short transaction.
Failure compensation locks the same wallet and uses the existing bounded
`refund_movement` service, which rejects over-refunds and duplicate reference
conflicts.

The frontend may display the current balance, but it cannot authorize a gem
amount or create a wallet entry. Stripe webhooks and Premium subscription
fulfillment remain separate financial flows and are not invoked by AI chat.
