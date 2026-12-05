# NEXUSAI - PHASE 4B OPENAI RUNTIME INCIDENT

**Date:** 2026-12-05
**Branch:** `test/openai-runtime-acceptance`
**Incident baseline:** `af0ac66`
**Runtime project:** `nexusai-phase4b-demo`

## Executive decision

The two owner generation attempts did not produce assistant messages. Both application requests were refunded exactly once. The wallet returned to 20 gems and the ledger remains balanced.

The confirmed application defect was model-identity normalization: the pricing catalogue accepted the configured alias `gpt-5.4-mini` but not the dated model snapshot documented by OpenAI, `gpt-5.4-mini-2026-03-17`. A completed response carrying that snapshot can therefore be converted into the application error `ai_model_unavailable` after the provider call, before usage is persisted.

The raw upstream response body and HTTP status were not persisted by the previous implementation. Therefore, an independent OpenAI account-access or request-status failure cannot be ruled out from local evidence alone. No additional OpenAI request was made during this investigation.

## 1. Preserved evidence

Evidence was collected before disabling real OpenAI access. No service was restarted until the request, wallet, ledger, budget, and log evidence had been collected.

| Item | Evidence |
|---|---|
| Request 1 | `78d81f6c-c9d1-43e7-a914-b1f7b81c95e3`, created 10:30:47 UTC |
| Request 2 | `dcb70907-d7b3-4450-928b-54ef41a8d63c`, created 10:31:17 UTC |
| Application status | Both `refunded` |
| Provider | Both `openai` |
| Stored provider model | Not stored for either failed request |
| Stored usage | `{}` for both requests |
| Stored application error | `ai_model_unavailable` for both requests |
| Assistant message | None for either request |
| Wallet balance | 20 gems |
| Database migration | `0007_ai_provider_cost` |

The backend access log contains the two message POSTs, but not the upstream provider body or status. The AI recovery log contains no error output, and neither request became a stale lease or recovery case.

## 2. SSE error and HTTP status

The backend emits the sanitized SSE payload through `backend/app/ai/router.py:227`:

```json
{"code":"ai_model_unavailable","refunded":true}
```

The browser therefore displayed the model-unavailable failure and refund messages. The SSE connection itself is an application stream and does not expose the upstream OpenAI HTTP status.

**Sanitized provider error code:** `ai_model_unavailable`
**Upstream HTTP status:** `NOT PERSISTED / NOT AVAILABLE`

The adapter currently maps both an OpenAI `BadRequestError` and an OpenAI `APIStatusError` with status `404` to this application code at `backend/app/ai/provider.py:115`. It can also use the same code if response pricing rejects an unknown model identifier. No raw provider exception was retained, so assigning `400` or `404` to these two historical calls would be speculation.

## 3. Root-cause analysis

### Confirmed application defect

`backend/app/ai/provider.py:235` uses the Responses API and then calculates cost from the response model identifier. Before this correction, `backend/app/ai/pricing.py:38` performed an exact catalogue lookup. The catalogue contained `gpt-5.4-mini`, but not the dated snapshot `gpt-5.4-mini-2026-03-17` documented on the official model page.

This failure path explains all local evidence:

1. Input moderation and the provider path occur before response normalization.
2. A completed response with a dated model identifier reaches pricing.
3. Exact pricing lookup raises `ValueError` for the snapshot.
4. The adapter exposes `ai_model_unavailable` and marks cost as potentially consumed.
5. The application refunds the 2-gem debit but deliberately retains the ambiguous external-cost reservation.
6. No assistant message or provider usage JSON is committed.

The path was reproduced with a mocked completed Responses result carrying `gpt-5.4-mini-2026-03-17`. The regression now passes after explicit snapshot-to-alias normalization.

### External uncertainty retained

The official OpenAI documentation confirms that `gpt-5.4-mini` supports the Responses API and `max_output_tokens`, and documents the dated snapshot. The local request parameters are therefore not proven invalid. However, because the upstream response body was not persisted, this report does not claim that the owner account definitely had model access or that OpenAI returned a specific HTTP status.

Official references: [GPT-5.4 mini model reference](https://developers.openai.com/api/docs/models/gpt-5.4-mini), [Responses create reference](https://developers.openai.com/api/reference/resources/responses/methods/create).

## 4. Financial integrity

The PostgreSQL evidence is:

| Invariant | Result |
|---|---|
| Message debits | Exactly 2 entries of `-2` gems |
| Refunds | Exactly 2 entries of `+2` gems, one matching each debit |
| Welcome credit | Exactly 1 entry of `+20` gems |
| Wallet balance | 20 gems |
| Ledger sum | 20 gems |
| Duplicate refunds | None |
| Assistant credits | None |
| Manual SQL financial mutation | None |

The wallet and ledger are **GO**. Application refunds do not prove that OpenAI incurred zero cost. The external API usage remains unknown and must not be treated as zero.

## 5. Budget and retry safety

The 2026-12-05 budget row remains:

| Field | Value |
|---|---:|
| Reserved tokens | 10,240 |
| Reserved cost | 15,360 micro-USD |
| Used tokens | 0 |
| Used cost | 0 micro-USD |
| Configured daily limit | 10,240 tokens / `$0.02` |

The reservations were intentionally retained because provider cost may have been consumed. No SQL reset or release was performed. A third maximum-size reservation cannot fit within the current daily token/cost envelope; no further real generation is authorized for this budget day.

`backend/app/ai/provider.py:195` continues to construct the SDK client with `max_retries=0`, so no automatic billable retry is introduced.

## 6. Corrections implemented

- Added the explicit `gpt-5.4-mini-2026-03-17` to `gpt-5.4-mini` pricing alias in `backend/app/ai/pricing.py:33`.
- Added pricing regression coverage in `backend/tests/test_ai_pricing.py:44`.
- Added a mocked completed-snapshot provider regression in `backend/tests/test_openai_provider.py:119`.
- Made the legacy-model cost-control fixture explicit in `backend/tests/test_ai_cost_controls.py:53`; production remains configured for `gpt-5.4-mini`.
- Preserved moderation, reservation, refund, lease fencing, server-only credentials, and `max_retries=0` behavior.
- No budget increase, fallback to mock in OpenAI mode, database migration, wallet edit, or credential change was made.

## 7. Validation results

All automated tests used fictional data, isolated test PostgreSQL, and no real OpenAI or Stripe network request.

| Validation | Result |
|---|---|
| Targeted pricing/provider tests | 18 passed |
| Full backend Pytest | 134 passed, 1 existing deprecation warning |
| Ruff | PASS |
| Frontend lint | PASS; 10 existing Fast Refresh warnings, 0 errors |
| Frontend typecheck | PASS |
| Frontend tests | 42 passed |
| Frontend build | PASS |
| Docker Compose/runtime configuration | PASS |
| Demo backend readiness after recovery | HTTP 200 |
| Stripe state after recovery | Disabled |
| Secret scan | PASS; no credential values committed or displayed |
| `git diff --check` | PASS |

The real demo runtime is now safely disabled:

```text
provider=mock; external=False; stripe=False; model=gpt-5.4-mini
```

The existing demo PostgreSQL container and volume were preserved. The separate test PostgreSQL container was stopped after validation; it had no persistent project volume.

## 8. Remaining risks and limitations

1. The historical upstream HTTP status and raw provider error body are unavailable because the previous code persisted only the normalized application code.
2. Actual OpenAI billing for the two attempts is unknown; the retained reservation is the safe application posture, not a billing statement.
3. The owner account's access to `gpt-5.4-mini` was not independently verified because no further OpenAI request was authorized.
4. The two-generation budget is reservation-based; there is no separate persisted request-count column.

## 9. Owner actions

1. Do not reactivate real OpenAI or attempt another generation on the current budget day.
2. Manually inspect the OpenAI Dashboard usage/billing view for the two attempt timestamps. Do not paste credentials into the repository or report.
3. If the Dashboard identifies a model-access or account-status error, resolve that account issue or select an approved accessible model before any retest. Do not increase the application budget.
4. After the budget day changes and after reviewing this report, use the masked launcher procedure already documented in `docs/audit/PHASE_4B_REAL_OPENAI_ACCEPTANCE.md:39`. Enter the key only at the prompt.
5. Perform at most the owner-authorized demonstration requests, then verify provider model, usage, wallet, ledger, and reservation state before any further work.

## 10. Final decisions

| Decision | Verdict | Reason |
|---|---|---|
| OpenAI configuration | **NO-GO** | Real access/model entitlement and historical upstream status remain unverified. |
| Provider implementation | **GO** | Snapshot pricing normalization is implemented and covered by tests. |
| Financial integrity | **GO** | Both debits were refunded exactly once; wallet and ledger equal 20. |
| Cost control | **GO** | Ambiguous reservations were retained; budget was not increased or reset; SDK retries remain disabled. |
| Manual retest | **NO-GO** | Current-day reservation capacity is exhausted for a maximum request and no new call is authorized. |
| Phase 4B acceptance | **NO-GO** | No successful real assistant generation was observed. |
| Autonomous Phases 4C-4G | **NO-GO** | Phase 4B acceptance and owner validation are incomplete. |

No push, merge, deployment, Stripe request, or additional OpenAI request was performed.
