# Narrative Engine

## State model

`narrative_states` stores one server-owned state per user and character. The current implementation records successful interaction count, milestone and version.

Milestones are deterministic:

- `beginning`: fewer than three successful interactions.
- `developing`: three through nine successful interactions.
- `established`: ten or more successful interactions.

## Safety boundary

Only successful, finalized AI requests advance the state. Replays and failed/refunded requests do not. Raw private messages and credentials are not copied into narrative state.

## Future extension

Additional narrative dimensions may be added through versioned server fields. They must preserve owner scoping, bounded data and the existing financial/idempotency invariants.
