# AI Safety Architecture

## Request boundary

The server validates length, moderation status, conversation ownership, character publication and wallet reservation before generation. The provider and model are selected from server configuration only.

## Content handling

Local moderation protects community text and user generation input. Memory extraction is opt-in through the conversation setting, bounded, deterministic and secret-aware. Retrieved context is explicitly non-instructional.

## Failure behavior

Provider failure, cancellation, timeout and stale recovery use the existing AI request lifecycle and restitution path. A successful response is finalized once; retries with the same idempotency key replay the stored terminal result.

## Release policy

MockAI is the isolated development provider. Real OpenAI requests are disabled in the standard runtime and were not made in this phase. Public community publication remains disabled until age assurance and moderation operations are approved.
