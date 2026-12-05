# NexusAI — Phase 4B Real OpenAI Demonstration Acceptance

**Date:** 2026-12-05
**Branch:** `test/openai-runtime-acceptance`
**Baseline:** `origin/main` / merge `f74550e` (PR #6)
**Runtime project:** `nexusai-phase4b-demo`
**External OpenAI calls:** none

## Executive decisions

| Gate | Verdict | Evidence / condition |
|---|---|---|
| Local runtime preparation | **GO** | Dedicated PostgreSQL, backend, recovery process, and frontend are running locally in Mock-only mode. |
| Credential configuration | **NO-GO** | No authorized OpenAI key variable was present in the ignored local configuration; owner injection is required. |
| Cost controls | **GO** | Conservative reservation is `$0.007680` per maximum generation and `$0.015360` for two; application budget is `$0.02`. |
| Real OpenAI demonstration | **CONDITIONAL** | Allowed only after owner budget approval, secure key injection, and model availability confirmation. |
| Phase 4C | **NO-GO** | Must wait for real demonstration acceptance. |

No OpenAI, Stripe, payment, production, remote Git, or billing-settings operation was performed.

## 1. Git baseline

- `git fetch origin` completed successfully.
- `origin/main` is `f74550e`, the merge commit for PR #6.
- `89ca251` and the Phase 4B CI authentication correction are ancestors of `origin/main`.
- The branch `test/openai-runtime-acceptance` was created directly from `origin/main`.
- Existing worktrees, remotes, ignored configuration, and PostgreSQL development data were preserved.
- No push, merge, reset, branch deletion, or destructive cleanup was executed.

## 2. Credential availability and isolation

The ignored root `.env` file exists, but no authorized `NEXUSAI_OPENAI_API_KEY` or `OPENAI_API_KEY` variable was present. The value of the file was never displayed or logged. No credential from another project was reused.

The provider remains server-only. The frontend receives only the API proxy URL and never receives the OpenAI key. The standard `compose.yaml` remains Mock-only and external-provider-disabled.

The launcher provides the owner injection procedure and it was validated with a fictional credential only. The exact owner activation command is:

```powershell
.\tools\start_openai_demo.ps1 -OwnerApproved -BudgetApproved -PromptForApiKey
```

`Read-Host -AsSecureString` masks the interactive entry. The launcher converts the value only in memory for Docker Compose interpolation, never places it in command arguments, files, reports, or normal output, removes it before starting the frontend, and clears it in `finally`. The frontend receives only the API proxy configuration. Do not run `docker compose config` after entering the key because rendered configuration can expose environment values.

## 3. Recommended model and official pricing

The recommended demonstration model is `gpt-5.4-mini`. The official model page lists the alias and snapshot, Responses support, and the following text-token prices:

- Input: `$0.75` per 1M tokens.
- Cached input: `$0.075` per 1M tokens.
- Output: `$4.50` per 1M tokens.
- `omni-moderation-latest` is the configured moderation model; the official moderation guide states that the moderation endpoint is free.

The previous `gpt-5-mini` entry remains in the catalogue only for compatibility tests. The official page marks it deprecated. The runtime default and demo override now use `gpt-5.4-mini`.

References: [GPT-5.4 mini](https://developers.openai.com/api/docs/models/gpt-5.4-mini), [OpenAI pricing](https://developers.openai.com/api/docs/pricing), [OpenAI moderation](https://developers.openai.com/api/docs/guides/moderation).

## 4. Demonstration budget

The isolated runtime is configured with:

| Control | Value |
|---|---:|
| Maximum context/input reservation | 4,096 tokens |
| Maximum output reservation | 1,024 tokens |
| Maximum tokens per reservation | 5,120 tokens |
| Maximum uncached input cost | `$0.003072` |
| Maximum output cost | `$0.004608` |
| Maximum estimated generation cost | `$0.007680` |
| Maximum estimated cost for two generations | `$0.015360` |
| Application daily token limit | 10,240 tokens |
| Application daily cost limit | `$0.020000` |
| Global provider concurrency | 1 |
| Request/generation timeout | 30 seconds |
| SDK retry policy | `max_retries=0` |

The two-generation maximum is below the requested `$0.10` ceiling. The PostgreSQL reservation uses the conservative maximum before provider invocation: two reservations consume 15,360 micro-USD; a third would exceed the 20,000 micro-USD daily budget and also exceed 10,240 daily tokens. There is no separate request-count column; the selected token/cost reservations enforce the effective two-generation limit for this configuration.

Application gem accounting remains separate: registration starts at 20 gems, and each successful generation debits exactly 2 gems. The planned two-generation flow therefore ends at 16 gems. No real generation has been executed, so this remains an acceptance scenario rather than observed evidence.

## 5. Isolated runtime

Dedicated files:

- `compose.phase4b-demo.yaml` — dedicated project, network, database, and volume.
- `compose.phase4b-demo.openai.yaml` — owner-approved OpenAI override; contains no secret value.
- `tools/start_openai_demo.ps1` — default Mock-only launcher and guarded owner activation path.

Verified runtime state:

| Component | Result |
|---|---|
| Project | `nexusai-phase4b-demo` |
| PostgreSQL | Healthy on `127.0.0.1:56434`; database `nexusai_demo` |
| PostgreSQL volume | `nexusai_phase4b_demo_postgres` |
| Backend | Healthy on `127.0.0.1:8104` |
| Migration | `0007_ai_provider_cost (head)` |
| Recovery process | Running continuously with 15-second interval |
| Provider | `mock` |
| External provider flag | `false` |
| Stripe | Disabled |
| Frontend | HTTP 200 on `http://127.0.0.1:5174/` |
| Catalogue | `free`, `starter`, `plus`, `premium` |

The exact browser URL for the prepared runtime is:

`http://127.0.0.1:5174/`

The backend readiness URL is `http://127.0.0.1:8104/health/ready`. The standard development Compose volume and database were not used or modified.

## 6. Validation performed

- Official OpenAI model, pricing, Responses compatibility, and moderation documentation reviewed.
- 36 focused pricing, security, and provider tests passed after switching the runtime default to `gpt-5.4-mini`.
- Ruff passed.
- Base and OpenAI-override Compose files passed configuration validation; the override requires an injected key.
- Launcher syntax passed.
- Launcher guard rejected owner-approved activation when no key was present.
- Masked prompt accepted a fictional credential; the isolated runtime reached `owner-approved-openai` without making a generation request, and the launcher process no longer retained the key afterward.
- Backend live and ready endpoints returned HTTP 200.
- Frontend returned HTTP 200.
- Catalogue returned all four server-side products.
- Runtime configuration confirmed Mock provider, external false, Stripe false, model `gpt-5.4-mini`, context/output limits, concurrency 1, daily budget, and recovery timeout.
- No automated test or browser flow generated a provider request against the active runtime.

Previously validated Phase 4B evidence remains valid: 132 backend tests passed in CI parity, 42 frontend tests passed, and remote PR #6 checks passed before this continuation branch was created.

## 7. Owner manual acceptance actions

Only after reviewing this report:

1. Run `.\tools\start_openai_demo.ps1 -OwnerApproved -BudgetApproved -PromptForApiKey` from the repository root and enter the owner-controlled key at the masked prompt.
2. Confirm the launcher reports `owner-approved-openai`, backend readiness, and the same frontend URL.
3. Use a synthetic account only; verify the initial 20-gem balance.
4. Open Atlas and send one technical question, then one context-dependent follow-up. Do not send more than two generations.
5. Verify the expected 18-gem and 16-gem balances and persisted conversation history.
6. Perform read-only verification of provider/model, token usage, estimated cost, moderation result, AI request status, wallet ledger, and exactly one 2-gem debit per successful generation.
7. Do not run `docker compose config` after entering the key because rendered configuration can expose environment values.

Do not deliberately create provider failures. Failure/refund behavior is already covered with mocked providers; no billable failure is required for this demonstration.

## Remaining blockers

- No local OpenAI key is configured; owner injection is required.
- The real demonstration is not validated and must not be claimed as successful until the owner performs the two-call scenario.
- Provider account access, actual returned usage, moderation response, latency, and billing records remain unverified.
- Phase 4C must remain blocked until the owner accepts the real demonstration.
