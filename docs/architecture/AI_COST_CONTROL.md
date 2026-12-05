# AI cost control

## Two separate accounting systems

Application gems and provider money are deliberately separate:

- one successful generation consumes the existing two-gem wallet movement;
- a failed terminal application request receives one idempotent gem
  restitution;
- OpenAI token usage and estimated USD cost are recorded independently; and
- returning gems does not claim that an OpenAI charge was reversed.

No automatic recharge or OpenAI billing-setting change is implemented.

## Reservation and reconciliation

OpenAI mode requires positive `NEXUSAI_AI_DAILY_TOKEN_LIMIT` and
`NEXUSAI_AI_DAILY_COST_LIMIT_USD`. Before the network request, the service
locks or creates the UTC `ai_budget_days` row and reserves:

`max_context_tokens + max_output_tokens`

and a conservative maximum cost using the approved model catalogue. The row
tracks `reserved_tokens`, `reserved_cost_microusd`, `used_tokens`, and
`used_cost_microusd`. PostgreSQL row locking prevents concurrent users from
spending the same daily capacity.

On verified success, the reservation is released and actual provider usage is
added to the used totals. The request records a single
`budget_reconciled_at`, so retries and replays cannot reconcile twice. If the
provider call may have happened but its result is ambiguous, the application
refunds gems but conservatively keeps the reservation until the UTC budget day
rolls over; no fabricated token or monetary usage is written.

If controls are missing, invalid, unavailable, or exhausted, the request fails
closed before provider invocation. OpenAI mode cannot use the Phase 4A mock as
a silent fallback.

## Usage record

Successful OpenAI requests persist sanitized `ai_requests.usage_json` fields:

- provider and actual model;
- input, output, cached-input, reasoning, and total tokens when supplied;
- generation duration and completion status;
- integer `estimated_cost_microusd` and currency;
- pricing version; and
- usage and cost provenance.

Monetary values use integer micro-USD arithmetic. The estimate is not an
OpenAI invoice and is not a claim about account billing.

## Current catalogue snapshot

The code catalogue records the pricing observed on 2026-12-04:

| Model | Input / 1M | Cached input / 1M | Output / 1M | Status |
|---|---:|---:|---:|---|
| `gpt-5-mini` | $0.25 | $0.025 | $2.00 | Deprecated on the official model page |
| `gpt-5.4-mini` | $0.75 | $0.075 | $4.50 | Current candidate in this catalogue |

References:

- [OpenAI models](https://developers.openai.com/api/docs/models)
- [OpenAI pricing](https://developers.openai.com/api/docs/pricing)
