# AI Memory Architecture

## Scope

Phase 4C adds bounded, user-scoped memory without introducing an external vector store or a second persistence system.

## Stored data

- `conversation_summaries` stores versioned, bounded summaries and message coverage.
- `memories` stores only explicit structured preferences, with character and owner scope.
- `conversations.memory_enabled` is the conversation-level retention switch.
- `deleted_at` and `active` provide soft-deletion semantics for retained memory.

## Safety rules

- Credentials, API keys, tokens and Stripe secrets are rejected before persistence.
- Summaries normalize whitespace, redact known secret patterns and remain length-bounded.
- Memory is never used as an instruction source; it is injected as untrusted user data.
- Every read and mutation is scoped to the authenticated owner and protected mutations require CSRF.
- Delete and clear operations remove or deactivate retained data without changing wallet or ledger records.

## Retention controls

The conversation endpoint supports `toggle`, `clear` and `reset`. The settings screen lists, edits and deletes retained memories through the API. Account anonymization removes summaries, memories and relationship data while retaining financial audit records required for ledger integrity.

## Known limitation

Extraction is deterministic and intentionally narrow. It currently recognizes preference phrases rather than attempting unrestricted personal-profile inference.
