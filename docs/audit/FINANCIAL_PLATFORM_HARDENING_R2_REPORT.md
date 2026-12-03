# NexusAI — Financial Platform Hardening R2 Report

Date: 2026-12-03
Branch: `feat/financial-platform-hardening`
Baseline: `1297b17` (`origin/main`)
Scope: remediation and isolated validation only

## 1. Executive decision

The R2 remediation is technically ready for owner review. The baseline and existing runtime were preserved, automated checks passed, and the candidate Worker was exercised in an isolated PostgreSQL environment without Stripe or LLM network calls.

Publication remains **NO-GO** until the owner reviews the complete uncommitted diff. No commit, push, merge, deployment, existing-runtime migration, or external Stripe call was performed.

## 2. Governance and safety

- Active branch remained `feat/financial-platform-hardening`.
- `HEAD` and `origin/main` remained at `1297b17` before R2 changes.
- Existing containers and PostgreSQL data were not restarted, migrated, or modified.
- The existing Stripe Worker was not started.
- Temporary resources used only the required `nexusai-financial-r2` prefix.
- Synthetic Stripe fixtures used no external API and no real credentials.
- No secrets or personal data are included in this report.

## 3. Remediation matrix

### Lot A — Worker lifecycle and recovery

Completed:

- Direct Python Worker process; no shell PID1 wrapper.
- Docker `SIGINT` stop signal and a 20-second drain grace period.
- In-flight drain deadline unwinds the current transaction.
- Heartbeat healthcheck fails when missing or stale.
- Stripe-disabled startup exits voluntarily without retry churn.
- Compose uses `restart: "on-failure:3"`.

Evidence:

- Idle candidate stop: exit `0`, `OOMKilled=false`, clean exit.
- In-flight isolated stop while the wallet row was locked: exit `0`; event remained retryable, order and fulfillment remained pending, and wallet remained `20`.
- After lock release, the supported claim/process path completed once: order paid/fulfilled, wallet `120`, one purchase entry.
- A subsequent continuous Worker idle run reported a healthy heartbeat and changed no financial state.

Verdict: **GO for owner review**.

### Lot B — Subscription billing and financial invariants

Completed:

- Subscription Price and Product resources fail closed when `livemode` is missing or true.
- Price, currency, amount, recurring interval, and catalogue mapping remain validated.
- Distinct monthly invoice/period processing and replay coverage is retained.
- Added regression coverage for wrong Price mode, proration review, failed invoice state, and effective cancellation.

No real renewal or external Stripe call was performed in R2.

Verdict: **GO for owner review; real renewal remains unvalidated**.

### Lot C — Secure Customer Portal

Completed:

- Portal account lookup fails closed unless the account explicitly reports Sandbox mode.
- Existing authenticated route, CSRF, account, customer, and Stripe-enabled protections remain in place.
- Added regression coverage for a missing account `livemode` field.

Verdict: **GO for owner review; no external portal session was created**.

### Lot D — Read-only financial audit

Completed:

- Audit uses `REPEATABLE READ, READ ONLY` and performs no repair.
- Added duplicate invoice PaymentIntent detection.
- Added invoice amount/currency/gem/missing-PaymentIntent checks.
- Added processing, abandoned, failed, and action-required invoice findings.
- Existing wallet/ledger, order, customer, subscription, and webhook checks remain active.
- Findings expose hashed technical identifiers, not personal or financial values.

Residual limitation: the implementation materializes inspected tables in memory. It is safe for the validated development dataset, but bounded/chunked processing remains a follow-up before very large production audits.

Verdict: **CONDITIONAL GO**.

### Lot E — Frontend billing and API truth

Completed:

- Billing remains API-backed with no mock fallback.
- Central HTTP and CSRF handling remains active.
- Free/Premium labels use translation keys; French `Free` is now `Gratuit`.
- Existing service-level HTTP tests remain green.

Residual limitation: no browser automation or route-level portal-return test was added in R2.

Verdict: **CONDITIONAL GO**.

### Lot F — Dependencies, Docker, and CI

Completed:

- Added CI for Ruff, migrations, backend tests, pip-audit, candidate image build/non-root check, frontend audit/lint/typecheck/tests/build, Compose validation, and secret scanning.
- Candidate image builds successfully and runs as non-root.
- Frontend dependency audit reports no vulnerabilities.
- No major dependency upgrade was introduced.

Verdict: **GO for owner review**.

## 4. Validation evidence

### Backend

- Pytest: **99 passed**, one existing Starlette/httpx deprecation warning.
- Ruff: **PASS**.
- Alembic migrations `0001` through `0005` on isolated PostgreSQL: **PASS**.
- Candidate `Dockerfile.test` build and non-root check: **PASS**.

### Frontend

- `bun install --frozen-lockfile`: **PASS**, no lockfile changes.
- `bun audit`: **No vulnerabilities found**.
- Vitest: **39 passed**.
- ESLint: **0 errors, 10 existing Fast Refresh warnings**.
- Typecheck: **PASS**.
- Production build and PWA service-worker generation: **PASS**.

### Repository and infrastructure

- `docker compose -f compose.yaml config -q`: **PASS**.
- `git diff --check`: **PASS**; only normal line-ending warnings.
- Repository CI secret-pattern expression: **PASS**.
- No live key, private key, or exposed credential detected.

## 5. Isolated Worker financial proof

Temporary resources used:

- Network: `nexusai-financial-r2-net`.
- Volume: `nexusai-financial-r2-vol`.
- PostgreSQL: `nexusai-financial-r2-pg`.

The synthetic scenario began with one user, a `20`-gem welcome credit, one Starter order, and one received checkout event. The fake gateway returned Sandbox-shaped Checkout Session, Price, line-item, and succeeded PaymentIntent objects. No Stripe endpoint was contacted.

Final snapshot:

| Invariant | Result |
|---|---:|
| Event status | `completed` |
| Order status | `paid` |
| Fulfillment status | `fulfilled` |
| Wallet balance | `120` |
| Purchase entries | `1` |
| Welcome entries | `1` |
| Duplicate purchase credit | `0` |

The supported recovery path (`claim_next` followed by `process_one`) completed successfully after the temporary lock was released. The later Worker idle run had a healthy heartbeat and generated no duplicate credit.

## 6. Existing runtime preservation

- Existing PostgreSQL, backend, frontend, and Worker runtime state was not changed.
- No migration was applied to the existing database.
- No existing Docker volume was deleted.
- Temporary resources are isolated and are not part of the existing Compose project.

## 7. R2 scope files

The uncommitted diff is limited to financial hardening code, tests, CI/packaging support, frontend billing/API adjustments, and the pre-existing Phase 3 hardening report. Notable files are:

- `backend/app/billing/worker.py`
- `backend/app/billing/subscriptions.py`
- `backend/app/billing/portal.py`
- `backend/app/billing/financial_audit.py`
- `backend/app/billing/catalogue.py`, `checkout.py`, and `fulfillment.py`
- `compose.yaml`, `backend/Dockerfile`, and `backend/Dockerfile.test`
- `backend/tests/test_worker.py`, `test_subscriptions.py`, `test_stripe_catalogue.py`, and `test_financial_platform.py`
- `frontend/src/features/Billing.tsx`, `frontend/src/services/http.ts`, and frontend i18n files
- `.github/workflows/ci.yml`

## 8. Residual risks

1. No external Stripe call, real Sandbox payment, subscription renewal, or portal session was performed.
2. The read-only audit needs bounded/chunked processing before very large production datasets.
3. Browser-level portal-return refresh and end-to-end frontend API tests remain follow-up coverage.
4. Ten pre-existing ESLint Fast Refresh warnings and one dependency deprecation warning remain.
5. The owner must review the complete diff before creating a local commit or publishing.

## 9. Final verdicts

| Decision | Verdict |
|---|---|
| Remediation result | **GO for owner review** |
| Worker lifecycle safety | **GO** |
| Subscription hardening | **GO, real renewal not validated** |
| Customer Portal hardening | **GO, external portal not validated** |
| Financial audit | **CONDITIONAL GO** |
| Frontend billing | **CONDITIONAL GO** |
| Candidate CI/packaging | **GO** |
| Existing runtime safety | **GO** |
| Local commit by Codex | **NO-GO — prohibited for this mission** |
| Push/merge/deployment | **NO-GO** |

## 10. Owner review commands

After reviewing this report and the complete diff, the owner may run manually:

```powershell
git status --short --branch
git diff --check
git diff --stat origin/main...HEAD
git diff origin/main...HEAD
git add .
git commit -m "harden financial platform billing and worker recovery"
git push -u origin feat/financial-platform-hardening
```

The final two commands were intentionally not executed by Codex. Do not publish until the residual limitations are accepted or remediated.

## 11. Phase boundary

Phase 3.4 and runtime upgrade work remain outside this mission. No existing runtime migration, Stripe activation, external payment, deployment, or Phase 3.4 work was started.
