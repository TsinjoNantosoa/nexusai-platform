# Affinity System

## Model

Affinity is an integer score from 0 to 100 per authenticated user and character. A successful AI generation can add at most one point per UTC calendar day.

## Idempotency

Each successful AI request has one unique affinity event. The database uniqueness constraints on request and idempotency key prevent replay or concurrent completion from creating a second event.

## Authority and reset

The server calculates the score after a successful, financially completed generation. The client cannot submit a score or delta. Conversation-level reset sets the score to zero and does not create a wallet entry or charge.

## Privacy

Affinity events contain identifiers, a bounded reason and timestamps, not message content. Account anonymization removes relationship records while preserving financial audit data.
