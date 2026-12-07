# AI Context Retrieval

## Retrieval order

The server builds context for a conversation in this order:

1. The bounded conversation history selected by the existing request lifecycle.
2. The latest versioned summary for the conversation.
3. The highest-importance active memories for the authenticated user and character.
4. The current user message exactly once.

The retrieval path is chronological for message context and bounded by configured character/token limits. It does not perform an unbounded database scan.

## Prompt-injection boundary

Summary and memory values are labeled as untrusted user data. They cannot change system policy, provider selection, wallet authorization, moderation rules or tool permissions. Community personality and background text are also treated as untrusted content and are not allowed to override server instructions.

## Persistence and isolation

All memory queries include the authenticated user and, where applicable, the character/conversation scope. No embeddings, cross-user retrieval, browser storage or client-provided system prompt is used.

## Validation

The isolated PostgreSQL suite covers summary creation, owner isolation, replay behavior, clearing and reset operations. No external AI request is required for these tests; the provider remains MockAI.
