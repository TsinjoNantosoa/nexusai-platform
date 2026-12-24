# Phase 2 API contract

The frontend uses same-origin `/api/v1` with `credentials: include`. Errors have the shape `{code, request_id, message}` and use the documented 401, 403, 404, 409, 422, 429, 501, and 503 classes.

Implemented endpoints:

- `GET /health/live`, `GET /health/ready`
- `GET /api/v1/auth/csrf`, `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `POST /api/v1/auth/logout`
- `GET /api/v1/users/me`
- `GET /api/v1/wallet`, `GET /api/v1/wallet/transactions?limit=&offset=`
- `GET /api/v1/billing/products`, `GET /api/v1/billing/subscription`
- `POST /api/v1/billing/subscription/checkout`, `POST /api/v1/billing/subscription/cancel`
- `GET /api/v1/billing/subscription/attempts/{id}` returns the state of one Premium
  Checkout to its owner: `pending`, `processing`, `fulfilled`, `review`, `failed`, or `expired`.
- `GET /api/v1/admin/catalogue` and `PATCH /api/v1/admin/catalogue/{slug}` (CSRF) let
  administrators edit the name, category, description, and personality of the four platform
  characters. Only the fields sent change, an empty text restores the original one, each edit
  increments the persona version and is audited, and community characters are never editable here.
- `GET /api/v1/admin/events` lists the 50 latest Stripe webhooks (incidents first), blocked or
  failed AI requests, and audit entries, without users, messages, amounts, or customer identifiers.
- `GET /api/v1/admin/reports` for administrators; current report data is empty until moderation is implemented.
- `GET /api/v1/characters` and `GET /api/v1/characters/{slug}` expose published character metadata only: slug, name, category, description, and avatar reference. `customDescription` is set when the description is not the original one that clients translate; `personality` is the edited public text of a platform character and stays `null` for community characters.
- `GET /api/v1/conversations`, `GET /api/v1/conversations/{id}`, and
  `GET /api/v1/conversations/{id}/messages` require the authenticated owner.
- `POST /api/v1/conversations` and `DELETE /api/v1/conversations/{id}` require
  authentication and CSRF. Conversation creation accepts only a published
  `character_id` slug.
- `POST /api/v1/conversations/{id}/messages` requires authentication, CSRF,
  a bounded `Idempotency-Key`, and a message of at most 2,000 characters.
  It returns `text/event-stream` frames named `delta`, `done`, or `error`.
  The server charges exactly two gems through the existing wallet ledger before
  generation, persists the user message, and persists the assistant message
  before emitting `done`. A terminal provider failure creates one compensating
  `restitution` entry. Replays of a completed key stream the durable result and
  never debit again; refunded requests are not automatically retried.

`POST /api/v1/billing/checkout` creates only server-authoritative Starter/Plus
one-time sessions. Premium uses the separate subscription Checkout endpoint.
Both endpoints require authentication, CSRF, a printable `Idempotency-Key`,
and server-side catalogue mappings. The subscription endpoint never credits
the wallet; `invoice.paid` processing is the only Premium credit trigger.
`POST /api/v1/billing/portal` remains reserved for a later billing phase and returns
`integration_pending` with 501. The existing frontend `HttpApiClient`
bootstraps CSRF and captures rotated `X-CSRF-Token` response headers.

Phase 4A uses only the server-side deterministic `mock` AI provider. Provider
prompts, model configuration, and unpublished characters are never returned by
the API. Memory controls, reports, blocking, export/delete, and external LLM
providers remain explicitly out of scope and return `integration_pending` in
the frontend adapter where no approved endpoint exists.
