# AI provider gateway

Phase 4A has one provider implementation: `MockAIProvider` in
`backend/app/ai/provider.py`.

## Contract

The gateway accepts a character name/slug, the validated user message, and a
maximum output-token budget. It returns an asynchronous stream of UTF-8 text
fragments and exposes a non-secret model label for usage accounting. The
orchestrator owns persistence, timeout, disconnect handling, moderation, and
financial compensation; providers never receive a database session or wallet
object.

## Mock guarantees

- Deterministic output and no network calls.
- No API key, prompt, or model configuration is read from the browser.
- Output is bounded by the configured 1,024-token maximum in Phase 4A.
- Unknown provider configuration fails closed at settings validation.

The mock is a demonstration and test provider, not a safety classifier or a
production-quality language model. Local moderation rejects control characters
and obvious script payloads; it does not claim comprehensive policy coverage.
A future real provider must be added behind the same gateway, with explicit
server-side credentials, timeouts, redaction, policy review, and isolated
tests before the provider setting is enabled.
