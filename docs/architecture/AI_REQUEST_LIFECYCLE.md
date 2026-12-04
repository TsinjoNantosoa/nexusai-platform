# AI request lifecycle

An AI request is a financial operation with a durable state machine:

```text
validated content
       |
       v
reserved --claim--> generating --commit final--> completed
   |                      |                         |
   +---- lease expiry ----+                         +-- replay: observe only
   |                      |
   +------ provider/moderation/disconnect failure -> refunded
```

## Reservation

The server validates session ownership, character publication, content
length/moderation, rate limits, and the idempotency fingerprint. A short
PostgreSQL transaction then locks the wallet, rejects another active request,
creates the user message and `ai_requests` row, and calls the existing
`apply_movement` service with `amount=-2` and reference `ai:{request_id}`.
The client cannot provide the cost or a wallet balance.

## Generation and stream

The reservation is claimed with a random lease token and expiry. Provider
execution occurs outside the database transaction. Provider fragments are
bounded in memory, validated, and then the complete assistant response is
committed before any `delta` frame is emitted. The client therefore receives a
progressive SSE presentation of a durable response, not an uncommitted token
stream. The server checks disconnects and a bounded timeout; it never keeps a
database transaction open while awaiting provider output.

## Terminal transitions

- Success creates one assistant message, stores bounded usage, clears the
  lease, marks `completed`, and commits before `done`.
- Provider error, timeout, output moderation failure, or a disconnect before
  finalization calls `refund_movement` with `ai_refund:{request_id}`. The
  request becomes `refunded`; a repeated compensation is idempotent and
  bounded by the debit.
- A completed request is never refunded after a client disconnect. A replay
  with the same key streams the persisted assistant message without a debit.
- An expired lease is fenced at finalization. The completing worker performs
  the one bounded refund if it wins the row lock after expiry; otherwise the
  recovery pass refunds the request and the old worker cannot finalize because
  the row status/token no longer match.

No `done` frame is emitted for a non-durable response. A refund failure leaves
the request recoverable and is reported as `ai_recovery_required`, rather than
pretending that the wallet was restored.
