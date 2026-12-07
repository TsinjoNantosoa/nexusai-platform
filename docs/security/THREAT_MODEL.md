# AI Platform Threat Model

## Assets

- Wallet balance, immutable ledger entries and billing/order history.
- Session and CSRF credentials.
- User messages, summaries and retained memories.
- Character prompts, moderation records and account-export data.
- Provider credentials and Stripe credentials.

## Threats and controls

| Threat | Control |
| --- | --- |
| Cross-user memory/character access | Owner-scoped queries and authenticated dependencies |
| Prompt injection through memory/community content | Untrusted-data boundary and server-owned system prompt |
| Double credit or affinity replay | Existing financial idempotency plus unique affinity events |
| Public unsafe character release | Moderation workflow and default-deny public-release gate |
| Credential persistence in memory/logs | Sensitive-pattern rejection, redaction and no frontend secrets |
| Account deletion erasing financial audit | Anonymization removes personal content but preserves wallet/ledger/audit records |
| Browser bypass of protected mutations | CSRF and same-origin/origin checks |

## Residual risks

The process-local AI semaphore is not a distributed concurrency lease. OpenAI acceptance and age/identity verification are not complete. Production deployment must add operational controls before public release.
