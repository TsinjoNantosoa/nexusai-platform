# NEXUSAI — PHASE 4A
## AI Conversation Engine, Persistent Chat, SSE and Transactional AI Billing

**Rapport de validation local — 2026-12-04**

> Rapport de l’implémentation initiale. Il est superseded for final acceptance
> by `docs/audit/PHASE_4A_FINAL_ACCEPTANCE.md`, which includes the additional
> concurrency, disconnection, fencing and continuous-recovery validation.

## A. Decision summary

Phase 4A is implemented on the isolated branch `feat/ai-conversation-engine` and validated against disposable PostgreSQL resources. The implementation is intentionally limited to the deterministic local mock provider. No Stripe request, LLM request, payment, deployment, merge, push, commit, or existing-runtime migration was performed.

| Area | Verdict | Scope and evidence |
|---|---|---|
| Character catalogue | GO | Four published seeded characters are available through public metadata-only endpoints. Private prompts and model configuration are not returned. |
| Persistent conversations | GO | Owner-scoped CRUD, bounded history, authorization and active-generation deletion guards are implemented and covered by tests. |
| SSE generation | GO | `delta`, `done` and `error` events are emitted by the local mock path; durable completion is committed before the terminal success event. |
| Transactional AI billing | GO | The existing wallet/ledger is used; reservation, one debit, one refund and replay behavior are covered in the isolated database. |
| Recovery | GO | Stale requests are refunded once; concurrent recovery calls were validated without a double refund. |
| Frontend API chat | GO | API-mode browser journey passed against an isolated candidate backend and frontend. |
| External LLM | NO-GO | Explicitly prohibited and not implemented; configuration rejects non-mock providers. |
| Existing runtime upgrade | NO-GO | No owner authorization was provided for migration or runtime modification. |
| Phase 4B | NO-GO | Phase 4A requires owner review and an approved local commit/runtime procedure first. |

**Overall Phase 4A implementation verdict: CONDITIONAL GO for owner review; NO-GO for commit, runtime upgrade, publication and Phase 4B until the owner gives the required explicit approvals.**

## B. Baseline and governance

- Repository: `nexusai-stripe`.
- Baseline: `origin/main` at `b99f2ec`.
- Working branch: `feat/ai-conversation-engine`.
- The branch was created from the latest fetched `origin/main`.
- Existing worktree `C:/Users/Tsinjo/Documents/projet/pixel-perfect-replica-main` was not modified.
- Remote configuration and history were not changed.
- No `git push`, merge, rebase, reset, deployment or destructive cleanup was executed.
- No commit was created because the Phase 4A instructions explicitly prohibit committing.
- `frontend/docs/CAHIER_DES_CHARGES.md` was not modified.

## C. Implemented architecture

### Database model and migration

Migration `0006_ai_conversation_engine` is additive after migration `0005` and creates:

- `characters`: public identity and private provider configuration, with four fixed published seeds: Atlas, Luna, Nova and Echo.
- `conversations`: owner, character, memory flag, summary/affinity fields and timestamps.
- `messages`: owner conversation messages with role and bounded content constraints.
- `ai_requests`: request key/fingerprint, lifecycle status, cost, unique debit/refund references, provider metadata, lease/fencing fields and message references.

The migration includes UUID keys, UTC timestamp columns, foreign keys, owner and recovery indexes, a unique `(user_id, request_key)` constraint, and a partial unique index allowing at most one active `reserved`/`generating` request per user.

### Request lifecycle

1. Authenticate and validate CSRF, owner, request key, content length and local moderation rules.
2. Lock the owner conversation and wallet in a short transaction.
3. Create the user message and one AI request, then reserve exactly two gems through the existing wallet service.
4. Claim the request with a lease/fencing token.
5. Call only the deterministic in-process mock provider outside the database transaction.
6. Buffer and validate the complete bounded response before exposing deltas.
7. Persist the assistant message and mark the request `completed` before sending the terminal success event.
8. On provider failure or stale recovery, refund exactly once through the existing wallet service and mark the request `refunded`.

Completed requests replay their persisted assistant message without a second debit. Refunded requests are terminal and are not silently retried with the same request key.

### Provider and controls

- `ai_provider` is restricted to `mock`.
- The provider receives a private server-side prompt and bounded recent context; neither is exposed in public character responses.
- Input is capped at 2,000 characters, output at 1,024 tokens/16,000 characters, context is bounded, and per-account/global concurrency controls are configured.
- Local moderation rejects control/script/javascript-like input before generation.
- Stripe and external LLM network access are not part of this phase.

## D. Migration and data-integrity evidence

The following operations used only the disposable `nexusai-phase4a-postgres` container and its temporary databases:

| Check | Result | Evidence |
|---|---|---|
| Fresh migration | PASS | Database `nexusai_phase4a_test2` upgraded from `0001` through `0006`; Alembic reached `0006`; four character seeds and bounded message constraints were present. |
| Upgrade from `0005` | PASS | Database `nexusai_phase4a_upgrade` was upgraded to `0005`, populated with synthetic user/wallet/welcome-ledger data, then upgraded to `0006`; the synthetic user, balance and ledger remained intact and four seeds were added. |
| Existing PostgreSQL preservation | PASS | The existing project PostgreSQL container, volume and data were not started, migrated, restored or changed. |
| Migration destructive behavior | PASS by review | The migration is additive; the downgrade function was not executed. |

No production or development database migration was run. The temporary databases and resources were retained rather than deleted because the repository safety rules require owner approval before deletion.

## E. API and SSE contract

Implemented API surface:

- `GET /api/v1/characters`
- `GET /api/v1/characters/{character_id}`
- `POST /api/v1/conversations`
- `GET /api/v1/conversations`
- `GET /api/v1/conversations/{conversation_id}`
- `DELETE /api/v1/conversations/{conversation_id}`
- `GET /api/v1/conversations/{conversation_id}/messages`
- `POST /api/v1/conversations/{conversation_id}/messages`
- `GET /api/v1/conversations/{conversation_id}/messages/stream`

The stream uses `text/event-stream` and supports `delta`, `done` and `error` events. Conversation and message reads use bounded pagination and owner checks. Public character output contains only `id`, `name`, `category`, `description` and `avatarRef`.

The frontend sends a stable idempotency key for an AI request but does not send a mock scenario to the API. API mode does not silently fall back to mock frontend state. Unsupported memory actions are disabled in API mode rather than pretending that an API operation succeeded.

## F. Financial-safety evidence

All observations below were made with synthetic users and disposable PostgreSQL data:

| Scenario | Observed result |
|---|---|
| Successful AI request | Starting wallet balance `20`; one AI debit of `2`; final balance `18`; user and assistant messages persisted. |
| Completed replay | Same request key returned the persisted result without another wallet debit or credit. |
| Provider failure | Error SSE path returned; the original debit was refunded once; net balance returned to the pre-request value. |
| Insufficient balance | The request was rejected without creating a financial debit. |
| Ten sequential requests | Ten successful requests exhausted the synthetic 20-gem balance; the next request was rejected without an additional debit. |
| Active-generation protection | A second active generation for the same account was rejected by the database/application guard; conversation deletion while active returned a conflict instead of cascading the request. |
| Ledger integrity | The tests verify one debit reference per completed request, one refund reference on failure/recovery, and use the existing wallet service rather than a second wallet implementation. |
| Double recovery | Concurrent stale-recovery calls produced one recovery and one no-op result; no double refund was observed. |

The stream-disconnect path is implemented with finalization independent of the client connection, but a separate real-browser disconnect fault-injection test was not performed. It remains a limitation of this local validation, not a claim of production-scale proof.

## G. Recovery and idempotence

The recovery command is available as:

```text
python -m app.ai.recovery --once
```

It only processes stale active AI requests, uses row locking/skip-locked behavior, refunds through the existing financial service, and does not call Stripe or an external provider. The isolated regression suite covers a stale reservation and concurrent recovery attempts. Continuous recovery is not enabled in the existing runtime by this phase.

## H. Security validation

- Authentication and CSRF checks are required on owner operations.
- Conversation and message endpoints enforce owner scoping; an IDOR test passed.
- Unpublished characters are inaccessible through the public catalogue path.
- Private system prompts and model configuration are not serialized in public responses.
- Input moderation and bounds are local and deterministic.
- Stripe network methods are prohibited by the backend test fixture; no Stripe call was made.
- No LLM network call or real provider credential was used.
- Secret filename scan found only the existing `.env.example` files.
- Secret-pattern hits were limited to existing test fixtures/example configuration and were reported only by redacted path/line; no actual credential value was displayed or added by Phase 4A.

## I. Frontend and browser evidence

- API-mode `Discovery` loads the published character catalogue from the backend rather than relying on static character data.
- API-mode `Conversations` does not present unsupported memory actions as working API features.
- Isolated candidate backend image: `nexusai-phase4a-backend:candidate`.
- Isolated backend port: `127.0.0.1:58173`.
- Isolated Vite frontend port: `127.0.0.1:58174`.
- The browser journey registered a fictional isolated user, verified the initial balance of 20, opened the Atlas catalogue/chat, sent a message, waited for the assistant response, reloaded the page, verified persisted history and verified the balance of 18.
- Browser result: `phase4a API browser journey passed`.
- No real provider, Stripe checkout, payment or external service was used.

## J. Automated validation results

| Validation | Result |
|---|---|
| Backend AI targeted tests | PASS — 5 passed |
| Backend full Pytest suite | PASS — 104 passed, 1 existing Starlette/httpx deprecation warning |
| Ruff | PASS — `All checks passed!` |
| Python compileall | PASS |
| Frontend Vitest | PASS — 41 tests in 6 files |
| Frontend ESLint | PASS — 0 errors, 10 existing Fast Refresh warnings |
| Frontend typecheck | PASS |
| Frontend production build | PASS — Vite/PWA build completed |
| Bun audit | PASS — no vulnerabilities in 747 packages |
| Python pip-audit | PASS — no known vulnerabilities; local project package skipped because it is not published on PyPI |
| Secret scan | PASS — no actual secret values found or displayed; only redacted fixture/example matches |
| `git diff --check` | PASS; only normal LF/CRLF conversion warnings were emitted |
| Isolated browser journey | PASS |

## K. Files changed

### Modified

- `README.md`
- `backend/app/billing/worker.py`
- `backend/app/core/config.py`
- `backend/app/db/models.py`
- `backend/app/main.py`
- `backend/tests/conftest.py`
- `docs/architecture/API_CONTRACT.md`
- `docs/architecture/DATABASE_SCHEMA.md`
- `frontend/docs/API_CONTRACT.md`
- `frontend/src/features/Conversations.tsx`
- `frontend/src/features/Discovery.tsx`
- `frontend/src/services/http.test.ts`
- `frontend/src/services/http.ts`

### Added

- `backend/app/ai/__init__.py`
- `backend/app/ai/characters.py`
- `backend/app/ai/moderation.py`
- `backend/app/ai/provider.py`
- `backend/app/ai/recovery.py`
- `backend/app/ai/router.py`
- `backend/app/ai/schemas.py`
- `backend/app/ai/service.py`
- `backend/migrations/versions/0006_ai_conversation_engine.py`
- `backend/tests/test_ai_conversations.py`
- `docs/architecture/AI_CONVERSATION_ENGINE.md`
- `docs/architecture/AI_PROVIDER_GATEWAY.md`
- `docs/architecture/AI_REQUEST_LIFECYCLE.md`
- `docs/architecture/AI_WALLET_INTEGRATION.md`
- `docs/operations/AI_REQUEST_RECOVERY.md`
- `frontend/tests/e2e/ai_api_journey.py`
- `docs/audit/PHASE_4A_AI_CONVERSATION_ENGINE_REPORT.md`

Generated `frontend/tsconfig.tsbuildinfo` was restored to the baseline and is not part of the intended change set.

## L. Runtime and temporary-resource handling

Only the following isolated resources were used:

- Network: `nexusai-phase4a`
- Volume: `nexusai-phase4a-postgres`
- Container: `nexusai-phase4a-postgres` — stopped
- Container: `nexusai-phase4a-backend` — stopped
- Candidate image: `nexusai-phase4a-backend:candidate` — retained for owner review
- Temporary databases: `nexusai_phase4a_test2` and `nexusai_phase4a_upgrade`

The temporary containers were stopped after validation. The volume/network/databases were not deleted because deletion requires owner approval. No existing NexusAI Stripe container, PostgreSQL volume, worker, Stripe configuration or development data was touched. The unrelated `etsbaron_laravel_local-mysql-1` container observed running at the end was not modified.

## M. Limitations and residual risks

1. The provider is deterministic mock-only. No LLM credentials, model quality, provider timeout behavior against a real service, or external moderation service was validated.
2. The global concurrency semaphore is process-local. A multi-instance deployment needs a distributed limit or an equivalent operational guarantee.
3. Recovery is an explicit command and is not yet wired into the existing runtime scheduler/worker.
4. Advanced memory, affinity evolution, community features, export, report/block workflows, age verification and production moderation are outside Phase 4A.
5. Existing production/development PostgreSQL was not migrated; the migration is validated only in disposable isolated databases.
6. No long-running production-style AI worker was started. The request path performs generation and persistence under the Phase 4A local mock design.
7. The Starlette/httpx deprecation warning and ten existing frontend Fast Refresh lint warnings remain non-blocking but should be handled in a maintenance pass.
8. No commit was created, so owner review of the complete uncommitted diff is still required.

## N. Final gates

| Gate | Verdict | Reason |
|---|---|---|
| Phase 4A code review | CONDITIONAL GO | Implementation and isolated validation are complete; owner must review the uncommitted diff. |
| Local commit | NO-GO for Codex now | The mission explicitly prohibits creating a commit; owner approval is required before commit. |
| Existing runtime migration | NO-GO | Not authorized; only isolated rehearsal was allowed. |
| Stripe Worker | NO-GO | Must remain untouched and is unrelated to the mock-only AI phase. |
| Stripe Sandbox | NO-GO | No payment or external Stripe operation is authorized or required for Phase 4A. |
| External LLM | NO-GO | Not authorized; provider configuration is fail-closed to mock. |
| Public deployment | NO-GO | No deployment validation or owner publication approval exists. |
| Phase 4B | NO-GO | Must wait for owner review, approved commit and any separately authorized runtime work. |

**Owner action required before any next phase:** review the complete diff, decide whether to approve a local commit, and separately authorize any migration/runtime operation. No command is proposed for push or merge in this report.
