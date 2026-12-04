# NexusAI

NexusAI is a French/English AI-character chat demonstration. The repository contains a portable React/Vite SPA and a Phase 2 FastAPI modular monolith foundation for real identity, sessions, PostgreSQL persistence, server-authoritative products, and a transactional gem wallet.

## Current status

- Phase 1.1 frontend stabilization is merged in the local `origin/main` baseline.
- Phase 2 implements registration, login, logout, current-user sessions, CSRF bootstrap, roles, wallet ledger primitives, products, migrations, health checks, and local Docker infrastructure.
- Stripe catalogue preparation, Sandbox-only hosted Checkout, signed webhooks, one-time Starter/Plus wallet fulfillment, and Premium subscription/invoice fulfillment are implemented through Phase 3.4. Phase 4A adds persistent owner-scoped conversations, deterministic mock-provider SSE, and transactional AI gem reservation/refund. Customer Portal, external LLM providers, advanced memory/moderation workflows, and production deployment remain later phases.

## Local startup

Requirements: Python 3.12, Docker Compose, Bun, and an available Docker daemon.

```powershell
docker compose --project-name nexusai-phase3-stripe up -d --build
cd frontend
bun install --frozen-lockfile
$env:VITE_DATA_MODE = "api"
$env:API_PROXY_TARGET = "http://127.0.0.1:8100"
bun run dev
```

The frontend runs at `http://localhost:5173`; the backend runs at `http://localhost:8100`. Compose uses PostgreSQL on `127.0.0.1:56432` and a Phase 3-specific volume/network. It does not touch another PostgreSQL service.

For the Stripe preparation worktree, use the project-specific ports `8100`, `56432`, and `56433`; see `docs/operations/STRIPE_SANDBOX_SETUP.md`. Never start this worktree against the Phase 2 volumes.

The backend container runs `alembic upgrade head` and the idempotent product seed at startup. The explicit procedure is:

```powershell
docker compose exec backend alembic upgrade head
docker compose exec backend python -m app.db.seed
```

After the owner has supplied private Sandbox credentials to the backend process, the explicit catalogue procedure is:

```powershell
docker compose --project-name nexusai-phase3-stripe exec backend python -m alembic upgrade head
docker compose --project-name nexusai-phase3-stripe exec backend python -m app.billing.bootstrap --dry-run
docker compose --project-name nexusai-phase3-stripe exec backend python -m app.billing.bootstrap --apply
docker compose --project-name nexusai-phase3-stripe exec backend python -m app.billing.bootstrap --verify
docker compose --project-name nexusai-phase3-stripe exec backend python -m app.billing.bootstrap --apply
```

The owner must inspect the Sandbox after `--apply`; Codex does not execute that command with owner credentials. The final repeat demonstrates idempotent reuse. See `docs/architecture/STRIPE_CATALOGUE.md` and `docs/operations/STRIPE_SANDBOX_SETUP.md`.

Webhook intake is available at `POST /api/v1/billing/webhooks/stripe`. It only
queues signed Sandbox events; a separate worker performs verified fulfillment:

```powershell
docker compose --project-name nexusai-phase3-stripe --profile stripe-demo up -d stripe-worker
docker compose --project-name nexusai-phase3-stripe exec backend python -m app.billing.worker --once
```

The standard Compose profile remains Stripe-disabled. Review
`docs/architecture/STRIPE_WEBHOOKS.md` and
`docs/operations/STRIPE_WEBHOOK_TESTING.md` before forwarding events.

Premium Checkout is available at `POST /api/v1/billing/subscription/checkout`
in API mode. It creates no wallet credit. The owner must perform any Sandbox
Premium payment manually; this repository does not create owner subscriptions,
advance Test Clocks, or claim a real renewal without owner evidence.

Integration tests use a separate disposable PostgreSQL service. They fail closed when the explicit test configuration is missing and never fall back to the development database:

```powershell
docker compose --profile test up -d postgres-test
Set-Location backend
$env:NEXUSAI_TEST_DATABASE_URL = "postgresql+psycopg://<test-role>:<test-password>@127.0.0.1:55433/nexusai_test"
$env:NEXUSAI_TEST_DATABASE_NAME = "nexusai_test"
$env:NEXUSAI_TEST_DATABASE_ROLE = "<test-role>"
$env:NEXUSAI_TEST_DATABASE_DISPOSABLE = "true"
$env:NEXUSAI_DEVELOPMENT_DATABASE_URL = "postgresql+psycopg://<dev-role>:<dev-password>@127.0.0.1:55432/nexusai"
python -m pytest tests -q
```

Only the disposable test service may be used for destructive fixture cleanup or Alembic downgrade validation. See `docs/operations/DATABASE_BACKUP_RESTORE.md` before any recovery operation.

Provisioning an administrator is explicit and requires an existing fictional local account:

```powershell
docker compose exec backend python -m app.auth.provision_admin --email admin@example.test
```

## Validation

Backend local environment and tests are documented in `docs/audit/PHASE_2_1_TEST_REPORT.md`. The PostgreSQL integration suite requires an isolated `nexusai_test` database and never uses SQLite as evidence for locking behavior. Frontend validation remains Bun-first.

For a production-shaped configuration, set `NEXUSAI_ENVIRONMENT=production`, `NEXUSAI_COOKIE_SECURE=true`, explicit HTTPS `NEXUSAI_ALLOWED_ORIGINS`, and explicit `NEXUSAI_TRUSTED_HOSTS`. Startup rejects unsafe production values; this does not claim TLS, CSP, distributed rate limiting, or production deployment readiness.

## Boundaries

Phase 4A AI requests are server-only and do not call Stripe or an external LLM.
After migration 0006, the published character catalogue is available at
`GET /api/v1/characters`. Authenticated conversation mutations require CSRF;
each message requires a stable `Idempotency-Key`, costs two gems, and streams
the durable assistant result over SSE. Use `python -m app.ai.recovery --once`
only against an explicitly isolated environment to compensate stale reserved
or generating requests.

Use `VITE_DATA_MODE=mock` for the independent in-memory demonstration. Use `VITE_DATA_MODE=api` only with the FastAPI service. No production credentials or real payment credentials belong in this repository.
