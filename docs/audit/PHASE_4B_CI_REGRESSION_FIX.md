# NexusAI — Phase 4B CI Security Regression Fix

**Date:** 2026-12-05
**Branch:** `feat/ai-provider-integration`
**Baseline:** `e868101` / `origin/feat/ai-provider-integration`
**Scope:** authentication session-rotation regression, CI parity, and Phase 4B security revalidation.

## Executive decision

| Gate | Verdict | Evidence |
|---|---|---|
| Confirmed root cause | **TEST-ONLY** | Duplicate cookies created by the test jar, not a session-revocation defect. |
| Session rotation | **GO** | Repeated targeted test: 5/5 passed; old session is rejected and new session remains usable. |
| Authentication security | **GO locally** | 39 integration/security tests passed; database revocation assertions pass. |
| Full backend tests | **GO locally** | 132 passed, 0 failed. |
| Local CI parity | **GO** | Ruff, migration, pip audit, Docker non-root, frontend checks, and secret checks pass locally. |
| Owner push | **GO for owner review** | No push was performed; the owner must push and inspect GitHub Actions. |
| Merge | **CONDITIONAL GO** | Only after remote push CI passes and the owner accepts the diff. |
| Real OpenAI demonstration | **NO-GO** | Separate budget approval and model selection remain required. |
| Phase 4C | **NO-GO** | Phase 4B remote CI and acceptance are not complete. |

No OpenAI, Stripe, payment, deployment, merge, or remote Git operation was performed.

## 1. Root-cause investigation

### Cookie evidence

The original test used:

```python
client.cookies.set("nexusai_session", old_session)
client.cookies.set("nexusai_csrf", old_csrf)
```

The diagnostic used the pinned local stack: Python 3.12.10, FastAPI 0.165.0, Starlette 1.10.0, HTTPX 0.28.1, and pytest 9.2.0.

Observed without printing token values:

| State | Result |
|---|---|
| Before login | 2 cookies, both `testserver.local`, path `/` |
| After login | 2 cookies, both `testserver.local`, path `/`; session and CSRF values changed |
| After the original `cookies.set` calls | 4 cookies: two server-scoped and two host-only cookies with identical names |
| Outgoing same-client Cookie header | Four names, including two `nexusai_session` entries and two `nexusai_csrf` entries |
| Same-client request using the old values | HTTP 200, proving the test did not send only the revoked session |
| Fresh client with one explicit old-cookie header | HTTP 401 |

The HTTP client jar therefore retained the response cookies and appended host-only cookies rather than replacing the server-scoped entries. Cookie ordering made the test request observe the still-valid new session. The application was not bypassing revocation.

### PostgreSQL evidence

The same diagnostic queried only session state and boolean comparisons, never token values:

- Exactly two session rows existed for the test user after login.
- `revoked_at` flags were `[True, False]` in creation order.
- The two stored token hashes were unique.
- The hash of the captured old token matched the revoked row.
- The hash of the captured new token matched the active row.
- The old session alone returned HTTP 401; the new session returned HTTP 200.

`backend/app/auth/service.py` still marks the previous session revoked, inserts the new session, and commits the transaction. `backend/app/auth/dependencies.py` rejects any session with non-null `revoked_at` or an expired timestamp. No application authentication code was changed by this fix.

## 2. Minimal correction

Only `backend/tests/test_integration.py` was corrected in the test commit `66ea65c`:

- Added `explicit_cookie_headers()` to construct exactly one `nexusai_session` and one `nexusai_csrf` request cookie.
- Replaced same-client `cookies.set` replay in the session-rotation test with a fresh `TestClient` and explicit headers.
- Added PostgreSQL assertions for two sessions, distinct hashes, old-session revocation, and new-session validity.
- Added explicit checks for old session HTTP 401, new session HTTP 200, old CSRF with new session HTTP 403, and current CSRF with new session HTTP 204.
- Applied the same isolated-cookie approach to the analogous revoked-session assertions in the CSRF test.
- Kept the security expectations unchanged; no `401` assertion was weakened, skipped, or marked xfail.

## 3. Authentication regression results

| Validation | Result |
|---|---|
| Session-rotation test repeated five times | 5 passed, 0 failed |
| `tests/test_integration.py tests/test_security_unit.py` | 39 passed |
| Registration/session issuance | Covered and passed |
| Login session and CSRF rotation | Passed |
| Previous session revoked in PostgreSQL | Passed |
| Previous session alone | HTTP 401 |
| New session alone | HTTP 200 |
| Old CSRF with new session | HTTP 403 |
| Current session/current CSRF | HTTP 204 logout succeeded |
| Expired sessions | Passed |
| Cross-account access | Passed |
| Failed login does not revoke valid session | Passed |
| Logout revocation | Passed |

## 4. CI-parity validation

The local backend job was reproduced with Python 3.12.10, pinned project/dev dependencies, and isolated PostgreSQL on port `56433`:

- Alembic migration to `head`: passed.
- `ruff check app tests`: passed.
- Full `pytest -q`: **132 passed, 0 failed** in 177.03 seconds.
- `pip-audit --local`: no known vulnerabilities; the local project package was skipped because it is not published on PyPI.
- Candidate image `nexusai-backend-ci-candidate:phase4b`: built successfully.
- Non-root container assertion: passed.

Frontend parity also passed:

- `bun install --frozen-lockfile`: passed with no changes.
- `bun audit`: no vulnerabilities found across 747 audited packages.
- Lint: 0 errors, 10 existing Fast Refresh warnings.
- Typecheck: passed.
- Vitest: 42 tests passed.
- Production build: passed.

Repository checks:

- High-confidence secret scan: no new credential patterns; no values displayed.
- `git diff --check`: passed after the correction.
- `frontend/docs/CAHIER_DES_CHARGES.md`: unchanged.
- Existing development database and Docker volumes: preserved.

## 5. Phase 4B regression safety

- OpenAI provider tests continue to use injected fake clients; no OpenAI key or external request was used.
- Stripe tests remain protected by the network-blocking fixture; no Stripe request was made.
- Mock-only default Compose behavior, AI context bounds, daily budget reservations, wallet debit/refund idempotency, SSE terminal behavior, continuous recovery, and Stripe functionality are included in the 132-test backend pass.
- No migration was applied to the existing development database.

## 6. Git and owner actions

The correction commit is local:

- `66ea65c` — `test(auth): verify session rotation with isolated cookies`

The report updates are local documentation commits and must remain unpushed until owner review. GitHub Actions has not been claimed as passing because the owner has not pushed this correction.

Recommended owner command:

```powershell
git switch feat/ai-provider-integration
git push origin feat/ai-provider-integration
```

After the push, verify both backend `push` and `pull_request` workflows before merging. The remote PR remains owner-controlled.

## Remaining blockers

1. Owner must push the local commit and verify GitHub Actions remotely.
2. Owner must accept the final diff and remote CI result before merge.
3. A real OpenAI demonstration remains separately blocked on explicit model and budget approval.
4. Phase 4C must not begin before Phase 4B acceptance.

