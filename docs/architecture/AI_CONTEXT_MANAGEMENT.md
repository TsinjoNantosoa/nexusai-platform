# AI context management

## Authoritative storage and isolation

PostgreSQL remains the source of truth for characters, conversations and
messages. Every conversation query is scoped by the authenticated `user_id`.
The provider receives only the character and the selected conversation; it
cannot query another conversation or user.

The server keeps character instructions private. The public character
catalogue contains no system prompt. The current message is loaded by its
persisted message ID and is excluded from the history query before the current
message is appended to the provider input.

## Bounded input

The current message is rejected when its deterministic UTF-8 token estimate is
over `NEXUSAI_AI_MAX_CONTEXT_TOKENS`; it is never silently truncated. Recent
history is bounded by:

- `NEXUSAI_AI_CONTEXT_MESSAGES`;
- `NEXUSAI_AI_CONTEXT_MAX_CHARS`; and
- the remaining configured context-token budget after the current message.

History entries that do not fit are omitted as older context, while the current
message is preserved in full. The local estimate is deliberately deterministic
and is not presented as provider-reported usage. Provider token counts remain
authoritative for cost accounting.

Responses input preserves `user` and `assistant` roles. The current message is
appended exactly once. No wallet balance, gem ledger entry, payment detail,
authentication credential, Stripe identifier, or database object is included
as prompt metadata.

Advanced summaries, embeddings, vector retrieval, and durable memory policies
remain outside Phase 4B and must not be inferred from the bounded history
implementation.
