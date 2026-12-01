# Stripe Premium subscription testing

Automated tests use the isolated PostgreSQL service and fake normalized Stripe
gateway responses. Stripe network access is prohibited by the test fixture;
owner Sandbox credentials and data are never used by Pytest.

## Local checks

From `backend/` with the disposable PostgreSQL variables configured:

```powershell
python -m pytest tests/test_subscriptions.py tests/test_webhooks.py -q
python -m ruff check app migrations tests
```

The targeted suite covers subscription Checkout mode and price authority,
idempotent attempts, signed-worker invoice fulfillment, wrong invoice amounts,
duplicate invoice events, existing wallet balances, and period-end
cancellation. The full suite remains the acceptance gate.

## Owner Sandbox flow

The owner may use a dedicated test account after reviewing the implementation:

1. Configure the already-approved Sandbox listener and backend secrets through
   the existing local mechanism; do not put secrets in Git or browser variables.
2. Register a dedicated NexusAI user and verify the initial 20-gem balance.
3. Start Premium Checkout from the API-mode pricing page and use a Stripe test
   card in the owner-controlled Sandbox.
4. Confirm the Checkout Session, subscription, first paid invoice, signed
   webhook, inbox event, worker result, one invoice fulfillment, one `+1500`
   ledger entry, and the updated wallet.
5. Request period-end cancellation from NexusAI and confirm Stripe reports
   `cancel_at_period_end=true` without deleting the subscription or wallet.

Codex must not create this owner subscription, submit the payment, or claim
these results before owner evidence is supplied.

## Test Clocks

Stripe documents Test Clocks/simulations for controlled renewal, failure, and
cancellation timing in a Sandbox. Use a dedicated simulation customer only.
The owner must confirm account permissions, webhook delivery, and the current
Dashboard/API workflow before creating or advancing a clock. This phase does
not create, advance, or delete an owner Test Clock automatically.

Expected renewal evidence is one new eligible `invoice.paid`, one completed
inbox event, one fulfilled invoice record, exactly one additional `subscription`
ledger entry of 1500 gems, and no change from duplicate delivery. A failed or
action-required invoice must leave the wallet unchanged until a later verified
paid invoice.

## Safety boundaries

- Standard Compose remains Stripe-disabled.
- No live keys, live resources, real cards, refunds, catalogue changes, or
  historical reconciliation are permitted.
- No `stripe trigger` is used for financial acceptance.
- Customer Portal and plan changes are Phase 3.5 scope.
