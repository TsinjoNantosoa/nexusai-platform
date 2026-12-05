# NexusAI — Phase 4B Implementation Report

**Date:** 2026-12-05
**Branch:** `feat/ai-provider-integration`
**Baseline:** `origin/main` / `d72a15a` (`Phase 4A` acceptance)
**Scope:** secure OpenAI provider integration, context controls, cost controls, frontend error handling, and isolated validation.

## Executive decision

| Decision | Verdict | Evidence / condition |
|---|---|---|
| Phase 4B implementation | **GO** | The provider, persistence, safeguards, tests, and documentation are implemented on the dedicated branch. |
| Local commit | **GO** | Phase 4B and authentication regression validation are green locally; remote CI still requires the owner's push. |
| OpenAI external activation | **NO-GO** | No real OpenAI call was made. Owner budget approval, model selection, and a separately approved two-call demo remain required. |
| Standard Compose external calls | **NO-GO by design** | `compose.yaml` forces `mock` and `NEXUSAI_AI_EXTERNAL_ENABLED=false`. |
| Push / merge / deployment | **NO-GO for Codex** | Remote publication and merge remain owner-only operations. |
| Phase 4C | **NO-GO** | Phase 4B owner review and external-provider acceptance are not complete. |

No Stripe call, payment, production deployment, or real OpenAI request was performed.

## Git and governance

- The implementation branch is `feat/ai-provider-integration`, based directly on the fetched `origin/main` at `d72a15a`.
- The remote URL and existing history were preserved; no remote operation, merge, push, reset, or destructive cleanup was executed.
- The separate worktree and existing development configuration were not modified.
- `frontend/docs/CAHIER_DES_CHARGES.md` was not changed.
- The disposable PostgreSQL test container was stopped after validation; its volume was not removed.

## Local commits

The validated implementation commit sequence recorded before the final audit-only report update contains:

- `3569e88` — `feat(ai): add secure OpenAI provider and cost controls`
- `f671932` — `test(ai): cover provider usage and budget safeguards`
- `bec2df5` — `fix(frontend): surface sanitized AI provider errors`
- `5bb3af8` — `chore(frontend): pin safe cross-spawn patch`
- `3392f87` — `docs(audit): finalize Phase 4B readiness`
- `4f953db` — `docs(audit): normalize Phase 4B report formatting`
- `32bbbd0` — `docs(audit): remove report trailing blank lines`
- `66ea65c` — `test(auth): verify session rotation with isolated cookies`

These commits are local only. The final audit-only report updates are visible in `git log origin/main..HEAD` and do not alter the implementation scope.

## Implemented controls

### Provider and configuration

- `backend/app/ai/provider.py` adds an async OpenAI Responses provider beside the existing Mock provider.
- The OpenAI client is server-side only, uses the configured API key, disables SDK retries with `max_retries=0`, uses a bounded timeout, and does not accept a caller-supplied base URL.
- `store=false` is sent for Responses requests, tools are omitted, and the model is checked against the server-side approved catalogue.
- `get_provider` never silently falls back from OpenAI to Mock.
- `backend/app/core/config.py` requires both an explicit external-provider flag and a key for OpenAI; inherited external credentials are rejected by test-safety checks.
- Context, output, timeout, daily token, and daily cost limits are validated at startup.

### Context, moderation, and privacy

- Character instructions are kept separate from bounded user/history input.
- The current message is included once; previous messages are bounded by configured message, character, and estimated-token limits. The current message is rejected when it exceeds the context budget rather than silently truncated.
- Input and output moderation are performed before content is sent or released. Refusals, empty output, malformed output, incomplete responses, and unavailable usage fail closed.
- Wallet, payment, authentication, provider credentials, and other secret-bearing values are not added to the provider prompt.
- The implementation documents `store=false` but makes no Zero Data Retention or GDPR guarantee.

### Cost and financial isolation

- `backend/app/ai/pricing.py` uses Decimal catalogue values and integer micro-USD accounting; it does not use floating-point money arithmetic.
- `ai_budget_days` and `ai_requests` store daily reservations, used tokens, used cost, provider/model, usage, duration, completion state, pricing version, and provenance.
- PostgreSQL row locking reserves daily token/cost capacity before an external request. Limits fail closed when configuration or reconciliation is unavailable.
- Successful provider usage reconciles the reservation. Known pre-provider failures release the reservation and refund the application debit; ambiguous post-provider failures retain the reservation conservatively for recovery.
- The application’s existing two-gem conversation debit remains distinct from external provider cost accounting.

### Streaming and frontend behavior

- `backend/app/ai/router.py` emits `delta`, `done`, and sanitized `error` events.
- Output is validated, moderated, and persisted before deltas and `done` are released. Failed requests do not emit `done`.
- Disconnect handling distinguishes a request that never reached the provider from a request whose provider call may have consumed budget.
- Frontend SSE parsing preserves the sanitized error code and refund state; localized English/French messages do not expose provider details and do not fall back silently to Mock.

### Migration and standard runtime

- `backend/migrations/versions/0007_ai_provider_usage_cost_controls.py` adds the budget-day table and additive AI request accounting columns.
- The migration was applied on disposable PostgreSQL and reported `0007_ai_provider_cost (head)`.
- Standard `compose.yaml` explicitly sets `NEXUSAI_AI_PROVIDER=mock` and `NEXUSAI_AI_EXTERNAL_ENABLED=false`, so ordinary Compose cannot activate billable external calls.

## Validation summary

| Area | Result |
|---|---|
| OpenAI provider contract and error mapping | 13 targeted tests passed |
| Pricing and integer cost arithmetic | 3 targeted tests passed |
| AI conversation regression suite | 12 tests passed |
| AI budget reservation/reconciliation | 2 isolated PostgreSQL tests passed |
| Security/configuration unit coverage | Included in 30-test combined targeted run; passed |
| Full backend `pytest -q` | 132 passed, 0 failed |
| Frontend Vitest | 42 passed |
| Frontend ESLint | 0 errors, 10 existing `react-refresh` warnings |
| Frontend typecheck | Passed |
| Frontend build | Passed |
| Ruff (`app migrations tests`) | Passed |
| `pip-audit` | No known vulnerabilities found |
| `bun audit` | No vulnerabilities found after compatible `cross-spawn` patch; 747 packages checked |
| Alembic disposable database check | Passed; `0007_ai_provider_cost (head)` |
| Docker Compose configuration | Standard and test profiles passed |
| Candidate backend image | Built as `nexusai-phase4b-backend-candidate:latest` |
| High-confidence secret scan | No high-confidence secret patterns found |
| `git diff --check` | Passed; only line-ending normalization warnings |

## Open issue and residual risks

### Backend suite gate

The former session-rotation failure was isolated to the test's cookie manipulation: `httpx` retained the server-scoped cookies and `cookies.set` added host-only cookies with the same names. The corrected test sends one explicit Cookie header per scenario and adds PostgreSQL revocation assertions. The full backend suite now passes with 132 tests and no authentication implementation change.

### External provider acceptance

- No real OpenAI request has been made, so account access, billing, organization policy, live model availability, latency, and provider-side moderation behavior remain unverified.
- The configured compatibility default is `gpt-5-mini`; the official model page currently marks that model deprecated. The owner must select and approve an available catalogue entry before activation. See the [official models documentation](https://developers.openai.com/api/docs/models) and [GPT-5 mini page](https://developers.openai.com/api/docs/models/gpt-5-mini).
- `store=false` reduces application-state storage but is not a Zero Data Retention guarantee; account-level data controls require separate owner/provider review. See [OpenAI data controls](https://developers.openai.com/api/docs/guides/your-data).
- Browser-level end-to-end validation against a live external provider was intentionally not run because no external call was authorized.

## Owner-only acceptance conditions

Before an external demo:

1. Review the implementation and test reports on this branch.
2. Confirm the remote GitHub Actions checks after the owner pushes the branch.
3. Choose an approved non-deprecated model and set a positive daily token and USD budget in ignored local configuration.
4. Approve a maximum of two Sandbox/demo calls and the corresponding budget.
5. Run the real demo manually with server-only credentials and verify sanitized errors, usage persistence, budget reconciliation, and wallet invariants.
6. Review the final diff and decide whether to merge manually after remote CI succeeds.

## Recommended local commit plan

If the owner accepts the conditional gate, the changes are suitable for local commits with these logical messages:

1. `feat(ai): add secure OpenAI provider and cost controls`
2. `test(ai): cover provider usage and budget safeguards`
3. `fix(frontend): surface sanitized AI provider errors`
4. `chore(frontend): pin safe cross-spawn patch`
5. `docs(audit): finalize Phase 4B readiness`

No remote command is authorized for Codex. The owner may review and later execute:

```powershell
git switch feat/ai-provider-integration
git push -u origin feat/ai-provider-integration
```

**Suggested PR title:** `feat(ai): integrate secure OpenAI provider with cost controls`
**Suggested PR description:** Adds a server-only OpenAI Responses provider with explicit activation, bounded context, moderation, fail-closed daily token/cost reservations, sanitized SSE/frontend errors, isolated tests, migration `0007`, and operational documentation. Standard Compose remains Mock-only. The session-rotation regression test now uses isolated explicit Cookie headers and verifies database revocation; local backend CI parity is green.
