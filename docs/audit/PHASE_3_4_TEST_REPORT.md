# Phase 3.4 — Validation and Quality Report

## Validation verdict

| Gate | Result |
| --- | --- |
| Backend regression | PASS — 87 tests |
| Subscription/webhook targeted tests | PASS — 11 tests |
| Ruff | PASS |
| Frontend typecheck | PASS |
| Frontend lint | PASS — 0 errors, 10 existing Fast Refresh warnings |
| Frontend tests | PASS — 37 tests |
| Frontend production build | PASS |
| PostgreSQL migration | PASS — `0005_stripe_subscriptions` at head |
| Docker Compose configuration | PASS |
| PostgreSQL health | PASS — isolated `postgres-test` healthy |
| Python dependency audit | PASS — no known vulnerabilities; local package skipped |
| Frontend dependency audit | CONDITIONAL — 2 moderate transitive findings |
| Secret scan | PASS — no credential assignments or exposed secrets |
| `git diff --check` | PASS |

## Commands and evidence

All backend database commands used the disposable PostgreSQL service on the
isolated test port with explicit database, role, and disposable-target
controls. No development database or existing application volume was used.

### Backend

```text
python -m ruff check app migrations tests
.............................................. PASS

python -m pytest tests/test_subscriptions.py tests/test_webhooks.py -q
11 passed, 1 warning

python -m pytest -q
87 passed, 1 warning
```

The warning is the existing Starlette/httpx deprecation warning from the test
environment; it does not affect test results.

### Frontend

```text
bun run typecheck
PASS

bun run lint
PASS — 0 errors, 10 existing Fast Refresh warnings

bun run test -- --run
37 passed in 5 files

bun run build
PASS — Vite production build and PWA service worker generated
```

The lint warnings are existing component-export warnings in shared UI/Auth
files, not errors introduced by Phase 3.4.

### Database and containers

```text
docker compose --project-name nexusai-phase3-stripe config -q
PASS

docker compose --project-name nexusai-phase3-stripe --profile test config -q
PASS

docker compose --project-name nexusai-phase3-stripe ps
postgres-test — healthy — 127.0.0.1:56433

python -m alembic current
0005_stripe_subscriptions (head)

python -m alembic upgrade head
PASS — PostgreSQL transactional migration
```

The standard Stripe-enabled demo was not started and no Stripe network call
was made by these checks.

## Dependency findings

`pip-audit` returned no known vulnerabilities for auditable Python packages;
the local `nexusai-backend` package was skipped because it is not published on
PyPI.

`bun audit` returned two moderate transitive findings:

- `glob` through `vite-plugin-pwa` → `workbox-build`.
- `minimatch` through ESLint/TypeScript tooling and `workbox-build`.

They affect local build/lint filesystem glob processing rather than the browser
bundle or backend runtime. The available fixes cross major-version boundaries
for the affected dependency chains, so this phase does not force an unsafe
override. The findings remain a conditional release risk and require a
separate dependency-maintenance change with compatibility testing.

## Secret and repository checks

- Tracked environment files: only the two committed examples.
- Credential-pattern matches: only fake `whsec_` fixture values, reported
  locally in redacted form.
- Credential assignments in tracked files: none.
- `git diff --check`: PASS.
- No `.env` owner file was modified or staged.

## Scope limitations

- No owner Sandbox subscription, payment, first invoice, renewal, Test Clock,
  cancellation, refund, or live request was created by Codex.
- Automated financial tests use normalized fake Stripe gateway responses and
  isolated PostgreSQL. They prove local invariants, not remote Stripe account
  configuration or delivery.
- Owner Sandbox acceptance must follow
  `docs/operations/STRIPE_SUBSCRIPTION_TESTING.md` before Phase 3.5.
