# AI provider testing

## Isolation rules

Automated tests run with the deterministic mock provider or an injected fake
OpenAI client. They never create an `AsyncOpenAI` client that can reach the
network. The test safety guard rejects inherited Stripe credentials, OpenAI
credentials, or `NEXUSAI_AI_EXTERNAL_ENABLED=true`.

Integration tests require the explicitly disposable PostgreSQL target defined
by `NEXUSAI_TEST_DATABASE_URL`, `NEXUSAI_TEST_DATABASE_NAME`,
`NEXUSAI_TEST_DATABASE_ROLE`, `NEXUSAI_TEST_DATABASE_DISPOSABLE=true`, and
`NEXUSAI_DEVELOPMENT_DATABASE_URL`. The test fixture applies migrations only to
that target and truncates only its test data.

## Covered contracts

Provider unit tests cover:

- Responses request shape, roles, private instructions, `store=false`, no
  tools, bounded output, and current-message uniqueness;
- actual usage extraction, integer cost calculation, pricing provenance, and
  missing usage rejection;
- incomplete, empty, refusal, malformed, moderation, and safe error paths; and
- no raw provider error propagation.

Integration tests cover:

- two-gem debit and exactly-once refund behavior;
- OpenAI daily token/cost reservation and actual usage reconciliation;
- exhaustion before a second provider invocation;
- budget release on a known pre-provider failure;
- idempotency, leases, disconnects, stale recovery, and existing mock behavior.

Frontend tests cover safe SSE error/refund parsing. No test asserts genuine
OpenAI quality and no test consumes API credits.
