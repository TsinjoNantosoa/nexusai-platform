# AI request recovery

`ai_requests` carries a lease expiry for requests in `reserved` or
`generating`. A process crash after the debit therefore does not require a
provider replay. Recovery claims stale rows with PostgreSQL row locks,
creates the one bounded compensation entry, and marks the request `refunded`.
Concurrent recovery passes use `SKIP LOCKED`; a second pass observes the
terminal state and creates no additional refund.

## Isolated invocation

Run only against a disposable, explicitly authorized test database or an
owner-approved runtime. Do not put credentials in command arguments or logs.

```powershell
python -m app.ai.recovery --once
```

The command uses `NEXUSAI_DATABASE_URL` and the normal settings validation. It
does not call Stripe, an LLM provider, or recreate an abandoned request.

For an owner-approved isolated runtime, a bounded continuous loop is available:

```powershell
python -m app.ai.recovery --interval 30
```

The loop opens and disposes its database engine for each pass, waits with an
interruptible stop event, handles `SIGINT`/`SIGTERM`, logs a failed pass and
continues with the next interval. Each pass is bounded by the PostgreSQL
connect, statement and lock timeouts and by the recovery batch limit. It must
be supervised as an operational service and must not be started against the
existing Phase 3 runtime without owner approval.

## Operator evidence

After a pass, inspect through an authorized read-only query or application
endpoint that the request is `refunded`, the wallet invariant holds, and the
ledger contains exactly one `restitution` for the request. Never repair a
wallet with direct SQL and never delete the request history.
