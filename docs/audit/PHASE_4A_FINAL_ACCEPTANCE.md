# NEXUSAI — PHASE 4A FINAL ACCEPTANCE
## AI Conversation Engine, Persistent Chat, SSE and Transactional AI Billing

Validation date: 2026-12-04
Repository: nexusai-stripe
Branch: feat/ai-conversation-engine
Baseline: origin/main at b99f2ec
Scope: local isolated validation only

## 1. Executive decision

Phase 4A is implemented, reviewed and validated in disposable isolated resources. The implementation is deliberately limited to the deterministic local mock provider. No Stripe request, external LLM request, payment, merge, push, production deployment or migration of the existing runtime was made.

| Decision | Verdict | Reason |
|---|---|---|
| Phase 4A implementation | GO | Required code, migration, API, SSE, wallet integration and frontend API path are implemented and validated. |
| Financial integrity | GO | Debit, refund, idempotency, lease fencing and recovery invariants pass isolated PostgreSQL tests. |
| SSE lifecycle | GO | Provider failures, disconnects before finalization, disconnects before done, durable replay and terminal states are covered. |
| AI recovery | GO | One-shot and continuous recovery paths are validated in isolation with bounded, signal-aware execution. |
| Local commits | GO | Owner explicitly authorized local commits after successful final review and validation; commits were created locally only. |
| Owner push | GO, owner-controlled | The branch is ready for owner review and manual push; Codex did not push. |
| Merge into main | NO-GO | Owner review, CI/PR review and final merge authorization remain outstanding. |
| Existing runtime migration | NO-GO | No authorization was given to migrate or restart the existing development runtime. |
| Stripe Worker | NO-GO for activation | The existing Stripe Worker remains outside this phase and was not started at runtime. |
| Stripe Sandbox | NO-GO for use | No Stripe call or payment is required or authorized for Phase 4A. |
| External LLM | NO-GO | Configuration is fail-closed to the local mock provider. |
| Phase 4B | NO-GO | Phase 4B must wait for owner validation and separate approval. |

## 2. Review scope and findings

The complete tracked diff and every untracked Phase 4A file were reviewed.

### Authentication, CSRF and ownership

- Owner operations use the existing authentication dependency.
- Mutating conversation operations require the existing CSRF dependency.
- Conversation and message queries include user ownership predicates.
- Foreign conversation identifiers return not-found behavior without disclosing ownership.
- Character endpoints expose published public metadata only.
- GET catalogue, conversation, message and wallet endpoints do not call wallet movement services or create AI requests.
- A regression test calls read endpoints before generation and verifies that balance and ledger remain unchanged.

### Prompt and provider confidentiality

- system_prompt and model_config_json remain server-side fields.
- Public character responses contain only id, name, category, description and avatarRef.
- Provider context is assembled server-side from the published character and bounded same-conversation history.
- The only permitted provider is mock; settings reject another provider.
- No browser-provided provider key is accepted.
- Logs contain request identifiers and bounded error codes, not prompts, message content, wallet references or credentials.

### Wallet and ledger boundaries

- Reservation calls the existing apply_movement service with a negative amount and unique ai request reference.
- Compensation calls the existing refund_movement service with ai_refund request reference.
- Debit and AI request reservation commit in one short transaction.
- Assistant persistence and the completed transition commit in one short transaction.
- Provider execution never holds a database transaction open.
- Refund references are unique and bounded by the original debit.
- No second wallet or direct SQL financial mutation was added.

### Idempotency, lease and fencing

- PostgreSQL enforces unique user/request-key pairs.
- A request fingerprint rejects reuse of a key with different content.
- The idempotency key is checked again after the conversation row lock. This closes the same-key race where two requests could both observe no row before one transaction committed.
- A partial unique index permits only one reserved or generating request per account.
- Generation claims use a random lease token and expiry.
- Finalization checks status, token and lease expiry.
- If a finalizer wins the row lock after lease expiry, it performs the single bounded refund rather than committing stale assistant content.
- If recovery wins first, the old finalizer cannot finalize or refund again.

### Conversation deletion and financial history

Conversation deletion locks the conversation and rejects:

- Active reserved or generating requests with generation_active.
- Any completed or refunded AI request history with conversation_financial_history.

The ai_requests conversation foreign key uses RESTRICT. This prevents a conversation cascade from deleting the financial request audit and breaking the relationship between a wallet movement and its AI request.

### Existing Stripe behavior

The only existing Stripe-related source change is the Windows portability guard in backend/app/billing/worker.py:

- SIGALRM registration and signal.alarm calls are guarded with hasattr(signal, SIGALRM).
- Linux and Unix behavior remains unchanged because the signal is still installed where supported.
- Windows no longer fails during worker startup because SIGALRM is unavailable there.
- No Stripe state machine, webhook fulfillment, catalogue mapping, payment behavior or financial service was changed.
- The full backend suite, including existing Stripe tests, passed.

## 3. SSE lifecycle and failure validation

### Stream behavior

Provider output is collected and bounded before persistence. The assistant message and completed request status commit before the first delta frame. The API then emits the durable response progressively as SSE fragments followed by done.

Phase 4A is therefore not a live provider-token stream. It is a progressive presentation of a response that is already durable. This prevents a client disconnect immediately before done from leaving a charged request without an assistant message.

Supported events:

- delta
- done
- error

### Targeted scenarios

The isolated AI test module contains 12 tests, including:

| Scenario | Result |
|---|---|
| Normal successful SSE | PASS |
| Provider failure | PASS; one refund, no assistant message |
| Disconnect during provider generation | PASS; one refund, no assistant message |
| Disconnect after durable completion but before done | PASS; one debit and one persisted assistant message |
| Process interruption after reservation | PASS; stale reservation recovered and refunded |
| Same idempotency key concurrently | PASS; one request and one debit |
| Same key replay after success | PASS; persisted response, no second debit |
| Same key after refund | PASS; terminal request is not restarted automatically |
| Recovery racing finalization | PASS; terminal completed or refunded state with no duplicate movement |
| Expired lease with old fencing token | PASS; stale finalizer cannot create assistant content |
| Active-generation deletion | PASS; deletion rejected |
| Completed financial-history deletion | PASS; deletion rejected and request audit retained |

All scenarios ended in a financially consistent terminal state. The targeted disconnect tests use an isolated ASGI request double to exercise is_disconnected and generator closure. The browser E2E validates the normal HTTP/SSE path, but a real TCP reset fault-injection test was not performed.

## 4. Financial invariant evidence

All financial observations used synthetic accounts and disposable PostgreSQL.

| Invariant | Evidence |
|---|---|
| Successful request | Balance 20 to 18; exactly one message debit of -2; one assistant message. |
| Failed request | Balance returns to 20; exactly one restitution; no assistant message. |
| Completed replay | Balance remains 18; no additional debit or refund. |
| Ten successful requests | Balance reaches 0; ten AI debit entries. |
| Eleventh request | Rejected for insufficient balance; no additional debit. |
| Concurrent same-key requests | One ai_requests row and one debit entry. |
| Recovery race | Exactly one terminal outcome; at most one restitution. |
| Stale fencing token | Old worker cannot commit after recovery; original debit is compensated once. |
| GET endpoints | Catalogue, conversation, message and wallet reads do not change balance or ledger. |

No financial state was fabricated and no direct SQL wallet repair was used.

## 5. Continuous AI recovery

Existing one-shot command:

~~~text
python -m app.ai.recovery --once
~~~

Continuous command:

~~~text
python -m app.ai.recovery --interval 30
~~~

Safety properties:

- Positive interval validation.
- One database engine per pass, disposed after the pass.
- Existing PostgreSQL connection, statement and lock timeouts.
- Recovery batch limit of 100 rows per pass.
- Row locks with SKIP LOCKED.
- One compensation reference per original debit.
- Signal-aware stop event for SIGINT and SIGTERM.
- Interruptible wait instead of uninterruptible sleep.
- Failed pass is logged and the next interval continues.
- No Stripe or external LLM call.
- No direct financial SQL mutation.

Validation evidence:

- The loop retries after a synthetic pass failure and stops safely.
- A real isolated PostgreSQL pass processed one stale request and stopped via the stop event.
- Concurrent recovery calls produced one recovery and one no-op result.

The loop is not activated in the existing development runtime. The semaphore and recovery loop are process-local; a multi-instance deployment needs distributed scheduling and concurrency controls.

## 6. Migration and PostgreSQL validation

### Fresh database

Temporary database: nexusai_phase4a_acceptance

- Alembic upgraded from the initial schema through 0006_ai_conversation_engine.
- Final Alembic version: 0006_ai_conversation_engine.
- Four seeded characters present.
- Unique request-key index present.
- Partial active-request index present.
- ai_requests.conversation_id foreign key confirmed as RESTRICT.

### Upgrade from 0005

Temporary database: nexusai_phase4a_upgrade2

Synthetic records were inserted before migration 0006:

- User.
- Wallet with balance 120.
- Welcome ledger entry.
- Product.
- Paid and fulfilled order.
- Active subscription.
- Fulfilled subscription invoice.

After upgrading from 0005 to 0006:

- Alembic version: 0006_ai_conversation_engine.
- Wallet balance: 120.
- Wallet entries: 1.
- Orders: 1.
- Subscriptions: 1.
- Subscription invoice fulfillments: 1.
- AI characters: 4.

The existing development database, PostgreSQL container, volume and data were not migrated, reset, restored or deleted.

## 7. Frontend and browser validation

Frontend API integration changes:

- Discovery uses the backend character catalogue in API mode.
- Unsupported memory actions are disabled in API mode.
- Stable AI idempotency keys are sent.
- No silent mock fallback exists in API mode.

Isolated browser runtime:

- Backend candidate: nexusai-phase4a-backend:acceptance.
- Backend URL: http://127.0.0.1:58173.
- Frontend URL: http://127.0.0.1:58174.
- PostgreSQL: temporary nexusai-phase4a-postgres.
- Stripe: disabled.
- Provider: local mock.

Browser journey result:

~~~text
phase4a API browser journey passed
~~~

The journey registered a fictional user, verified 20 starting gems, loaded Atlas from the API catalogue, sent a message, received an assistant response, verified balance 18, reloaded the page and verified persisted history.

The frontend dev server, backend candidate and temporary PostgreSQL container were stopped after validation.

## 8. Complete validation results

| Check | Result |
|---|---|
| Backend AI targeted tests | PASS — 12 passed |
| Backend full Pytest | PASS — 111 passed, 1 existing Starlette/httpx warning |
| Ruff | PASS |
| Python compileall | PASS |
| Frontend Vitest | PASS — 41 tests in 6 files |
| Frontend ESLint | PASS — 0 errors, 10 existing Fast Refresh warnings |
| Frontend typecheck | PASS |
| Frontend production build | PASS |
| Isolated browser E2E | PASS |
| Bun audit | PASS — no vulnerabilities in 747 packages |
| pip-audit | PASS — no known vulnerabilities; local package skipped because it is not published on PyPI |
| Secret scan | PASS — 22 redacted fixture/example pattern hits, no real credential exposed or added |
| git diff --check | PASS; only normal LF/CRLF conversion warnings |
| Authoritative specification guard | PASS; frontend/docs/CAHIER_DES_CHARGES.md unchanged |

## 9. Local commits

The owner authorized local commits after successful review and validation.

1. 0de9cfb — feat(ai): implement persistent conversation engine and transactional gem billing
2. 1a6e7be — test(ai): validate streaming interruption and financial recovery
3. Documentation and final acceptance commit — docs(audit): finalize Phase 4A acceptance; this report and documentation updates

No commit was pushed. No merge or Pull Request was created automatically.

## 10. Files included in the local change set

### Application and migration

- backend/app/ai/__init__.py
- backend/app/ai/characters.py
- backend/app/ai/moderation.py
- backend/app/ai/provider.py
- backend/app/ai/recovery.py
- backend/app/ai/router.py
- backend/app/ai/schemas.py
- backend/app/ai/service.py
- backend/app/billing/worker.py
- backend/app/core/config.py
- backend/app/db/models.py
- backend/app/main.py
- backend/migrations/versions/0006_ai_conversation_engine.py
- frontend/src/features/Conversations.tsx
- frontend/src/features/Discovery.tsx
- frontend/src/services/http.ts

### Tests

- backend/tests/conftest.py
- backend/tests/test_ai_conversations.py
- frontend/src/services/http.test.ts
- frontend/tests/e2e/ai_api_journey.py

### Documentation

- README.md
- docs/architecture/API_CONTRACT.md
- docs/architecture/DATABASE_SCHEMA.md
- docs/architecture/AI_CONVERSATION_ENGINE.md
- docs/architecture/AI_PROVIDER_GATEWAY.md
- docs/architecture/AI_REQUEST_LIFECYCLE.md
- docs/architecture/AI_WALLET_INTEGRATION.md
- docs/operations/AI_REQUEST_RECOVERY.md
- docs/audit/PHASE_4A_AI_CONVERSATION_ENGINE_REPORT.md
- docs/audit/PHASE_4A_FINAL_ACCEPTANCE.md
- frontend/docs/API_CONTRACT.md

Excluded generated artifacts:

- frontend/tsconfig.tsbuildinfo
- frontend/dist/
- Python cache directories.

The authoritative specification remains excluded and unchanged.

## 11. Temporary resources and runtime preservation

Temporary resources retained for owner-controlled cleanup:

- Docker network: nexusai-phase4a.
- Docker volume: nexusai-phase4a-postgres.
- Temporary databases: nexusai_phase4a_test2, nexusai_phase4a_upgrade, nexusai_phase4a_acceptance and nexusai_phase4a_upgrade2.
- Candidate image: nexusai-phase4a-backend:acceptance.

Temporary containers were stopped. No Docker volume or network was deleted. No existing NexusAI runtime or PostgreSQL service was started, migrated or modified. The unrelated etsbaron_laravel_local-mysql-1 container was not changed.

## 12. Remaining risks and limitations

1. The AI provider remains deterministic mock-only; no real model quality, provider API timeout or external moderation service was tested.
2. The global semaphore and in-process rate limiter are process-local and are not sufficient for a multi-instance deployment.
3. Continuous recovery is implemented but not activated by the existing runtime or scheduler.
4. A real network-level TCP disconnect/fault-injection test was not performed; ASGI disconnect behavior was covered by isolated generator tests.
5. Advanced memory, affinity evolution, community features, exports, report/block workflows, age verification and production moderation are out of scope.
6. The Starlette/httpx deprecation and ten existing frontend Fast Refresh warnings remain non-blocking maintenance items.
7. The local commits have not passed owner CI or Pull Request review.

## 13. Owner publication procedure

Codex did not execute these commands. After reviewing the complete diff and local commits, the owner may publish manually with:

~~~powershell
git switch feat/ai-conversation-engine
git status
git log --oneline --decorate -3
git push origin feat/ai-conversation-engine
~~~

The owner must independently review the remote result and decide whether to open and merge a Pull Request. No push, Pull Request or merge was automated.

## 14. Suggested Pull Request

Title:

~~~text
feat(ai): add persistent conversations with transactional gem billing
~~~

Description:

~~~text
## Summary
- add migration 0006 for characters, conversations, messages and AI requests
- add owner-scoped conversation APIs and durable SSE responses
- use the existing wallet ledger for atomic two-gem reservation/refund
- add idempotency, lease fencing, stale recovery and concurrent safety
- integrate the backend catalogue and API chat path in the frontend
- add isolated browser and PostgreSQL regression coverage

## Validation
- backend: 111 tests passed
- AI integration/concurrency: 12 tests passed
- frontend: 41 tests passed
- Ruff, ESLint, typecheck and production build passed
- Bun audit and pip-audit report no known dependency vulnerabilities
- isolated browser journey passed with Stripe disabled and local mock AI

## Scope boundary
- no external LLM
- no Stripe calls or payments
- no existing runtime migration
- no production deployment
~~~

## 15. Final owner gates

- Phase 4A implementation: GO.
- Financial integrity: GO.
- SSE lifecycle: GO.
- AI recovery: GO.
- Local commit: GO; commits are local and validated.
- Owner push: GO only after owner review; not executed by Codex.
- Merge into main: NO-GO until owner review and CI/PR approval.
- Existing runtime migration: NO-GO without separate explicit approval.
- Stripe Sandbox: NO-GO for this phase.
- Phase 4B: NO-GO until owner validation and merge decision.
