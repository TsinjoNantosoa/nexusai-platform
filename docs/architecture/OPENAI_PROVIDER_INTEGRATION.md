# OpenAI provider integration

## Scope

Phase 4B adds an optional server-side `OpenAIAIProvider` beside the existing
deterministic `MockAIProvider`. The default remains `mock`; selecting `openai`
is an explicit, fail-closed configuration decision. The provider has no access
to authentication, Stripe, PostgreSQL sessions, wallets, or ledger services.

The implementation uses the pinned official Python SDK `openai==3.60.0` and
the asynchronous Responses API. The client is created with the server-side
secret, the configured timeout, and `max_retries=0`. No custom base URL is
accepted and no provider-side tools are enabled.

## Request pipeline

1. The API authenticates the owner of the conversation and applies local input
   validation, rate limiting, and moderation.
2. PostgreSQL creates one idempotent `AIRequest`, reserves two application
   gems, and, in OpenAI mode, reserves the configured daily token and cost
   capacity.
3. The lease is claimed. The provider receives a private character
   instruction, bounded same-conversation history, and the current user
   message exactly once.
4. Input moderation runs before the Responses request. The request uses
   `store=false`, bounded `max_output_tokens`, `stream=false`, and no tools.
5. The response must be `completed`, contain visible text, contain usable
   provider usage, and pass output moderation before it can be persisted or
   emitted through SSE.
6. The durable assistant message and financial completion are committed before
   the validated response is presented as `delta` and `done` frames.

The browser never selects the model, sends a provider key, receives a system
prompt, or receives raw SDK errors. An OpenAI failure is never silently changed
into a mock response.

## Normalized failures

Authentication, quota, rate limit, availability, model, connection, timeout,
incomplete, empty, refusal, malformed-response, and moderation failures map to
stable application error codes. Raw exception messages, request bodies, keys,
and provider response details are not included in API responses or logs.

An ambiguous failure does not trigger an automatic provider retry. Application
gems are refunded at most once; an OpenAI cost is not represented as refunded
merely because application gems were returned.

## Data retention and privacy

`store=false` requests response storage is disabled for the Responses API. It
is not a Zero Data Retention or full GDPR guarantee. Account metadata, wallet
records, payment details, authentication credentials, Stripe identifiers, and
hidden reasoning are not constructed as provider prompt inputs. Development
demonstrations use synthetic conversations only.

References:

- [Responses API create reference](https://developers.openai.com/api/reference/python/resources/responses/methods/create)
- [Migrate to the Responses API](https://developers.openai.com/api/docs/guides/migrate-to-responses)
- [OpenAI data controls](https://developers.openai.com/api/docs/guides/your-data)
- [OpenAI moderation](https://developers.openai.com/api/docs/guides/moderation)
