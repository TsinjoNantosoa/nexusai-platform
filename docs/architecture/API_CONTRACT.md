# Phase 2 API contract

The frontend uses same-origin `/api/v1` with `credentials: include`. Errors have the shape `{code, request_id, message}` and use the documented 401, 403, 404, 409, 422, 429, 501, and 503 classes.

Implemented endpoints:

- `GET /health/live`, `GET /health/ready`
- `GET /api/v1/auth/csrf`, `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `POST /api/v1/auth/logout`
- `GET /api/v1/users/me`
- `GET /api/v1/wallet`, `GET /api/v1/wallet/transactions?limit=&offset=`
- `GET /api/v1/billing/products`, `GET /api/v1/billing/subscription`
- `POST /api/v1/billing/subscription/checkout`, `POST /api/v1/billing/subscription/cancel`
- `GET /api/v1/admin/reports` for administrators; current report data is empty until moderation is implemented.

`POST /api/v1/billing/checkout` creates only server-authoritative Starter/Plus
one-time sessions. Premium uses the separate subscription Checkout endpoint.
Both endpoints require authentication, CSRF, a printable `Idempotency-Key`,
and server-side catalogue mappings. The subscription endpoint never credits
the wallet; `invoice.paid` processing is the only Premium credit trigger.
`POST /api/v1/billing/portal` remains reserved for Phase 3.5 and returns
`integration_pending` with 501. The existing frontend `HttpApiClient`
bootstraps CSRF and captures rotated `X-CSRF-Token` response headers.
