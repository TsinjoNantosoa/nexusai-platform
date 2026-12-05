import asyncio
from types import SimpleNamespace

import httpx2
import pytest
from app.ai.provider import AIProviderError, OpenAIAIProvider, ProviderContext
from app.core.config import Settings
from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AuthenticationError,
    RateLimitError,
)


def provider_settings(**overrides: object) -> Settings:
    return Settings(
        ai_provider="openai",
        ai_external_enabled=True,
        openai_api_key="fictional-test-key",
        ai_daily_token_limit=10000,
        ai_daily_cost_limit_usd="1",
        **overrides,
    )


def context() -> ProviderContext:
    return ProviderContext(
        character_name="Atlas",
        character_slug="atlas",
        system_prompt="Private character instructions.",
        recent_messages=(("user", "Previous question"), ("assistant", "Previous answer")),
        user_content="Current question",
        max_output_tokens=128,
    )


class FakeClient:
    def __init__(self, response: object | None = None, moderation: list[object] | None = None):
        self.responses = SimpleNamespace(create=self.create_response)
        self.moderations = SimpleNamespace(create=self.create_moderation)
        self.response = response
        self.moderation = moderation or [
            SimpleNamespace(results=[SimpleNamespace(flagged=False)]),
            SimpleNamespace(results=[SimpleNamespace(flagged=False)]),
        ]
        self.response_kwargs: dict[str, object] = {}
        self.moderation_kwargs: list[dict[str, object]] = []

    async def create_response(self, **kwargs: object) -> object:
        self.response_kwargs = kwargs
        return self.response

    async def create_moderation(self, **kwargs: object) -> object:
        self.moderation_kwargs.append(kwargs)
        if not self.moderation:
            raise RuntimeError("moderation fixture exhausted")
        return self.moderation.pop(0)


def completed_response(model: str = "gpt-5-mini") -> SimpleNamespace:
    return SimpleNamespace(
        status="completed",
        model=model,
        output_text="Safe provider response.",
        output=[],
        usage=SimpleNamespace(
            input_tokens=20,
            output_tokens=8,
            total_tokens=28,
            input_tokens_details=SimpleNamespace(cached_tokens=4),
            output_tokens_details=SimpleNamespace(reasoning_tokens=2),
        ),
    )


def provider_error(
    error_type: type[Exception], status: int = 500, body: object = None
) -> Exception:
    request = httpx2.Request("POST", "https://api.openai.com/v1/responses")
    if error_type is APITimeoutError:
        return APITimeoutError(request)
    if error_type is APIConnectionError:
        return APIConnectionError(request=request)
    response = httpx2.Response(status, request=request)
    return error_type("fictional provider failure", response=response, body=body)


def test_responses_request_is_private_bounded_and_usage_is_normalized() -> None:
    client = FakeClient(response=completed_response())
    provider = OpenAIAIProvider(provider_settings(), client=client)

    result = asyncio.run(provider.generate(context()))

    assert result.text == "Safe provider response."
    assert result.usage["provider"] == "openai"
    assert result.usage["model"] == "gpt-5-mini"
    assert result.usage["input_tokens"] == 20
    assert result.usage["output_tokens"] == 8
    assert result.usage["cached_input_tokens"] == 4
    assert result.usage["reasoning_tokens"] == 2
    assert result.usage["total_tokens"] == 28
    assert isinstance(result.usage["estimated_cost_microusd"], int)
    assert result.usage["usage_provenance"] == "provider_response"
    assert client.response_kwargs["store"] is False
    assert client.response_kwargs["stream"] is False
    assert "tools" not in client.response_kwargs
    assert client.response_kwargs["instructions"] == "Private character instructions."
    assert client.response_kwargs["max_output_tokens"] == 128
    input_messages = client.response_kwargs["input"]
    assert isinstance(input_messages, list)
    assert [message["role"] for message in input_messages] == ["user", "assistant", "user"]
    assert input_messages[-1]["content"] == "Current question"
    assert sum(message["content"] == "Current question" for message in input_messages) == 1
    assert len(client.moderation_kwargs) == 2


def test_snapshot_model_is_priced_without_rejecting_completed_response() -> None:
    client = FakeClient(response=completed_response("gpt-5.4-mini-2026-03-17"))
    provider = OpenAIAIProvider(provider_settings(), client=client)

    result = asyncio.run(provider.generate(context()))

    assert result.usage["model"] == "gpt-5.4-mini-2026-03-17"
    assert result.usage["estimated_cost_microusd"] > 0


@pytest.mark.parametrize(
    ("response", "code"),
    [
        (SimpleNamespace(status="incomplete"), "ai_incomplete"),
        (
            SimpleNamespace(
                status="completed",
                output_text="",
                output=[],
                usage=SimpleNamespace(input_tokens=1, output_tokens=1, total_tokens=2),
                model="gpt-5-mini",
            ),
            "ai_empty_response",
        ),
        (SimpleNamespace(status="completed", output_text="ok", output=[]), "ai_usage_unavailable"),
        (
            SimpleNamespace(
                status="completed",
                output_text="not shown",
                output=[SimpleNamespace(type="message", content=[SimpleNamespace(type="refusal")])],
                usage=SimpleNamespace(input_tokens=1, output_tokens=1, total_tokens=2),
                model="gpt-5-mini",
            ),
            "ai_refusal",
        ),
    ],
)
def test_provider_rejects_unusable_responses(response: object, code: str) -> None:
    client = FakeClient(response=response)
    provider = OpenAIAIProvider(provider_settings(), client=client)

    with pytest.raises(AIProviderError) as error:
        asyncio.run(provider.generate(context()))

    assert error.value.code == code


def test_moderation_rejects_input_and_output_before_sse_release() -> None:
    input_client = FakeClient(
        response=completed_response(),
        moderation=[SimpleNamespace(results=[SimpleNamespace(flagged=True)])],
    )
    with pytest.raises(AIProviderError, match="ai_input_moderation_rejected") as input_error:
        asyncio.run(OpenAIAIProvider(provider_settings(), client=input_client).generate(context()))
    assert input_error.value.budget_may_have_been_consumed is False
    assert input_client.response_kwargs == {}

    output_client = FakeClient(
        response=completed_response(),
        moderation=[
            SimpleNamespace(results=[SimpleNamespace(flagged=False)]),
            SimpleNamespace(results=[SimpleNamespace(flagged=True)]),
        ],
    )
    with pytest.raises(AIProviderError, match="ai_output_moderation_rejected") as output_error:
        asyncio.run(OpenAIAIProvider(provider_settings(), client=output_client).generate(context()))
    assert output_error.value.budget_may_have_been_consumed is True


def test_moderation_failure_is_safe_and_no_raw_error_is_exposed() -> None:
    class BrokenModeration:
        async def create(self, **_kwargs: object) -> object:
            raise RuntimeError("fictional provider secret should never escape")

    client = FakeClient(response=completed_response())
    client.moderations = BrokenModeration()
    provider = OpenAIAIProvider(provider_settings(), client=client)

    with pytest.raises(AIProviderError) as error:
        asyncio.run(provider.generate(context()))

    assert error.value.code == "ai_moderation_unavailable"
    assert "fictional" not in str(error.value)


@pytest.mark.parametrize(
    ("error_type", "status", "body", "expected"),
    [
        (AuthenticationError, 401, {}, "ai_authentication_failed"),
        (
            RateLimitError,
            429,
            {"error": {"code": "insufficient_quota"}},
            "ai_quota_exceeded",
        ),
        (RateLimitError, 429, {}, "ai_rate_limited"),
        (APITimeoutError, 500, None, "ai_timeout"),
        (APIConnectionError, 503, None, "ai_provider_unavailable"),
        (APIStatusError, 500, {}, "ai_provider_unavailable"),
    ],
)
def test_openai_sdk_errors_are_normalized_without_retry(
    error_type: type[Exception], status: int, body: object, expected: str
) -> None:
    class ErrorClient(FakeClient):
        async def create_response(self, **_kwargs: object) -> object:
            raise provider_error(error_type, status, body)

    client = ErrorClient(response=completed_response())
    provider = OpenAIAIProvider(provider_settings(), client=client)

    with pytest.raises(AIProviderError) as error:
        asyncio.run(provider.generate(context()))

    assert error.value.code == expected
