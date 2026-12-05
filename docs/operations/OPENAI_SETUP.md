# OpenAI setup

## Safe defaults

The normal Compose backend is explicitly forced to:

```text
NEXUSAI_AI_PROVIDER=mock
NEXUSAI_AI_EXTERNAL_ENABLED=false
```

This prevents the standard local runtime from making billable provider calls.
The React bundle never receives an OpenAI variable.

## Server-only configuration

Use the ignored local backend environment configuration, not Git, Vite
variables, Docker build arguments, command-line arguments, or source files:

```text
NEXUSAI_AI_PROVIDER=openai
NEXUSAI_AI_EXTERNAL_ENABLED=true
NEXUSAI_OPENAI_API_KEY=<server-side-secret>
NEXUSAI_AI_OPENAI_MODEL=gpt-5.4-mini
NEXUSAI_AI_MAX_CONTEXT_TOKENS=4096
NEXUSAI_AI_MAX_OUTPUT_TOKENS=1024
NEXUSAI_AI_REQUEST_TIMEOUT_SECONDS=45
NEXUSAI_AI_DAILY_TOKEN_LIMIT=<owner-approved-positive-limit>
NEXUSAI_AI_DAILY_COST_LIMIT_USD=<owner-approved-positive-limit>
NEXUSAI_AI_MODERATION_MODEL=omni-moderation-latest
```

`gpt-5-mini` remains in the server-side pricing catalogue for compatibility
tests, but the official model page marks it deprecated. The runtime default and
the owner-approved demonstration candidate are `gpt-5.4-mini`; the owner must
still verify availability and approve the budget before a real request. An
arbitrary model name or base URL is rejected by design.

## Demonstration gate

No real OpenAI request was made during Phase 4B implementation or automated
testing. A real demonstration is limited to two synthetic generations and is
**NO-GO until the owner approves the budget**.

At the configured maximum of 4,096 input/context tokens and 1,024 output
tokens, the model-only upper estimates are:

- `gpt-5-mini`: `$0.003072` per generation; `$0.006144` for two;
- `gpt-5.4-mini`: `$0.007680` per generation; `$0.015360` for two.

These are estimates from the recorded catalogue, exclude any account-level
billing differences, and must be recomputed if the owner selects another
model or limits. Moderation and service limits must still be verified at the
time of approval.

`store=false` is a data-control setting, not a Zero Data Retention or full GDPR
commitment. Production moderation and compliance remain release gates.

References:

- [OpenAI models](https://developers.openai.com/api/docs/models)
- [OpenAI pricing](https://developers.openai.com/api/docs/pricing)
- [OpenAI data controls](https://developers.openai.com/api/docs/guides/your-data)
