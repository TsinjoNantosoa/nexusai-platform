# AI conversation engine

Phase 4A adds a server-authoritative, local-only conversation engine to the
FastAPI modular monolith. It is deliberately bounded: it persists chat
history, charges the existing gem wallet, and streams a deterministic mock
response. It does not call Stripe, an external LLM, or a browser-provided key.

## Components

- `characters` stores public slug/name/category plus private prompt and model
  configuration. Only published rows are returned by `/api/v1/characters`.
- `conversations` is owned by `user_id` and references a published character.
- `messages` stores ordered user and assistant content. It is deleted with a
  conversation that has no financial request history and never returned across
  accounts.
- `ai_requests` is the financial and lifecycle record. Its unique
  `(user_id, request_key)` makes a client retry an observation, not a new paid
  operation.
- `app.ai.provider.MockAIProvider` is the only Phase 4A provider. The settings
  validator rejects any other provider instead of silently falling back.

## HTTP surface

All paths are under `/api/v1`:

- `GET /characters` and `GET /characters/{slug}` are public and published-only.
- `GET /conversations`, `GET /conversations/{id}`, and
  `GET /conversations/{id}/messages` require the authenticated owner. Both
  list endpoints use bounded `limit`/`offset` pagination and return offset
  headers.
- `POST /conversations` and `DELETE /conversations/{id}` require owner auth,
  CSRF, and a published character slug.
- `POST /conversations/{id}/messages` requires owner auth, CSRF, a bounded
  `Idempotency-Key`, and content between 1 and 2,000 characters.

The message endpoint emits `delta`, `done`, or `error` SSE frames. Provider
output is buffered and bounded; the assistant row and request status commit
before the first `delta`, so a client disconnect before `done` cannot leave a
successful financial request without its durable assistant response.

## Security boundaries

Authentication and CSRF use the existing session dependencies. Every
conversation query includes `user_id`; an unknown or foreign UUID is returned
as `not_found`, not as a distinguishable ownership error. Prompts, model
configuration, provider internals, lease tokens, and wallet references are
not API fields. API mode has no mock fallback in the frontend: the server is
the only authority for AI output and wallet movement.

Advanced memory, affinity mutation, reports, blocking, export/delete, and
external moderation/provider integrations are not implemented in Phase 4A.
The frontend keeps those actions explicitly pending rather than claiming a
false success.

Deletion locks the conversation and rejects while a request is `reserved` or
`generating`. It also rejects any conversation with completed or refunded AI
request history. The database foreign key uses `RESTRICT`, preserving the
request audit and preventing a conversation cascade from orphaning a debit.

Recovery is available as a one-shot command and as a bounded, signal-aware
continuous loop with `--interval`. Each pass uses the database statement and
lock timeouts, `SKIP LOCKED`, and the existing wallet compensation service.
The loop is not activated by the existing runtime and process-local controls
are not sufficient as a distributed multi-instance scheduler.

The provider receives only the server-built persona and a bounded suffix of
the same conversation. No cross-conversation or cross-user memory is loaded.
