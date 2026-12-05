import asyncio
import time
from collections.abc import AsyncIterator, Iterable
from dataclasses import dataclass
from typing import Any

from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AsyncOpenAI,
    AuthenticationError,
    BadRequestError,
    PermissionDeniedError,
    RateLimitError,
)

from app.core.config import Settings

from .pricing import calculate_cost_microusd, pricing_for


class AIProviderError(RuntimeError):
    def __init__(
        self,
        code: str = "ai_failure",
        *,
        budget_may_have_been_consumed: bool = False,
    ) -> None:
        super().__init__(code)
        self.code = code
        self.budget_may_have_been_consumed = budget_may_have_been_consumed


@dataclass(frozen=True)
class ProviderContext:
    character_name: str
    character_slug: str
    system_prompt: str
    recent_messages: tuple[tuple[str, str], ...]
    user_content: str
    max_output_tokens: int


@dataclass(frozen=True)
class ProviderResult:
    text: str
    usage: dict[str, Any]


def _value(source: object, name: str, default: Any = None) -> Any:
    if isinstance(source, dict):
        return source.get(name, default)
    return getattr(source, name, default)


def _usage_integer(usage: object, name: str) -> int | None:
    value = _value(usage, name)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def _nested_usage_integer(usage: object, parent: str, name: str) -> int | None:
    details = _value(usage, parent)
    if details is None:
        return None
    return _usage_integer(details, name)


def _moderation_flagged(result: object) -> bool:
    results = _value(result, "results")
    if not isinstance(results, Iterable) or isinstance(results, str | bytes | dict):
        raise AIProviderError("ai_moderation_unavailable")
    first = next(iter(results), None)
    flagged = _value(first, "flagged") if first is not None else None
    if not isinstance(flagged, bool):
        raise AIProviderError("ai_moderation_unavailable")
    return flagged


def _refusal_present(response: object) -> bool:
    output = _value(response, "output", ())
    if not isinstance(output, Iterable) or isinstance(output, str | bytes | dict):
        return False
    for item in output:
        if _value(item, "type") == "refusal" or _value(item, "refusal"):
            return True
        content = _value(item, "content", ())
        if not isinstance(content, Iterable) or isinstance(content, str | bytes | dict):
            continue
        if any(_value(part, "type") == "refusal" for part in content):
            return True
    return False


def _response_text(response: object) -> str:
    output_text = _value(response, "output_text")
    if isinstance(output_text, str):
        return output_text.strip()
    output = _value(response, "output", ())
    fragments: list[str] = []
    if isinstance(output, Iterable) and not isinstance(output, str | bytes | dict):
        for item in output:
            content = _value(item, "content", ())
            if not isinstance(content, Iterable) or isinstance(content, str | bytes | dict):
                continue
            for part in content:
                text = _value(part, "text")
                if isinstance(text, str):
                    fragments.append(text)
    return "".join(fragments).strip()


def _map_openai_error(error: Exception) -> AIProviderError:
    if isinstance(error, AuthenticationError):
        return AIProviderError("ai_authentication_failed")
    if isinstance(error, PermissionDeniedError):
        return AIProviderError("ai_provider_unavailable")
    if isinstance(error, RateLimitError):
        return AIProviderError(
            _rate_limit_code(error), budget_may_have_been_consumed=True
        )
    if isinstance(error, APITimeoutError):
        return AIProviderError("ai_timeout", budget_may_have_been_consumed=True)
    if isinstance(error, APIConnectionError):
        return AIProviderError("ai_provider_unavailable", budget_may_have_been_consumed=True)
    if isinstance(error, BadRequestError):
        return AIProviderError("ai_model_unavailable", budget_may_have_been_consumed=True)
    if isinstance(error, APIStatusError):
        if error.status_code == 429:
            return AIProviderError(
                _rate_limit_code(error), budget_may_have_been_consumed=True
            )
        if error.status_code in {401, 403}:
            return AIProviderError("ai_authentication_failed")
        if error.status_code == 404:
            return AIProviderError("ai_model_unavailable", budget_may_have_been_consumed=True)
        return AIProviderError("ai_provider_unavailable", budget_may_have_been_consumed=True)
    return AIProviderError("ai_failure", budget_may_have_been_consumed=True)


def _rate_limit_code(error: Exception) -> str:
    body = _value(error, "body")
    if isinstance(body, dict):
        details = body.get("error")
        if isinstance(details, dict) and details.get("code") == "insufficient_quota":
            return "ai_quota_exceeded"
    return "ai_rate_limited"


class MockAIProvider:
    model = "nexusai-local-mock-v1"

    async def generate(self, context: ProviderContext) -> ProviderResult:
        responses = {
            "atlas": "Je structure votre problème technique en étapes concrètes.",
            "luna": "Je transforme votre idée en pistes créatives concrètes.",
            "nova": "Je transforme votre objectif en prochaine action concrète.",
            "echo": "Je poursuis votre histoire dans un cadre narratif non explicite.",
        }
        response = (
            f"{context.character_name} répond en mode démonstration locale : "
            f"{responses.get(context.character_slug, 'Je peux vous aider à avancer.')}"
        )
        words = response.split()
        response = " ".join(words[: context.max_output_tokens])
        return ProviderResult(
            text=response,
            usage={
                "provider": "mock",
                "model": self.model,
                "completion_status": "completed",
                "usage_provenance": "local_mock_no_provider_usage",
            },
        )

    async def stream(self, context: ProviderContext) -> AsyncIterator[str]:
        result = await self.generate(context)
        for start in range(0, len(result.text), 24):
            await asyncio.sleep(0)
            yield result.text[start : start + 24]


class OpenAIAIProvider:
    model = "openai"

    def __init__(self, settings: Settings, client: Any | None = None) -> None:
        if settings.openai_api_key is None or not settings.ai_external_enabled:
            raise AIProviderError("ai_external_disabled")
        self.settings = settings
        self.client = client or AsyncOpenAI(
            api_key=settings.openai_api_key.get_secret_value(),
            timeout=settings.ai_request_timeout_seconds,
            max_retries=0,
        )

    @staticmethod
    def _input_messages(context: ProviderContext) -> list[dict[str, str]]:
        messages = [
            {"role": role, "content": content}
            for role, content in context.recent_messages
            if role in {"user", "assistant"} and content
        ]
        messages.append({"role": "user", "content": context.user_content})
        return messages

    async def _moderate(self, content: str, *, output: bool = False) -> None:
        try:
            result = await self.client.moderations.create(
                model=self.settings.ai_moderation_model,
                input=content,
            )
            flagged = _moderation_flagged(result)
        except AIProviderError:
            raise
        except Exception as error:
            mapped = _map_openai_error(error)
            raise AIProviderError(
                "ai_moderation_unavailable",
                budget_may_have_been_consumed=(
                    output or mapped.budget_may_have_been_consumed
                ),
            ) from None
        if flagged:
            raise AIProviderError(
                "ai_output_moderation_rejected" if output else "ai_input_moderation_rejected",
                budget_may_have_been_consumed=output,
            )

    async def generate(self, context: ProviderContext) -> ProviderResult:
        started = time.monotonic()
        await self._moderate(context.user_content)
        try:
            response = await self.client.responses.create(
                model=self.settings.ai_openai_model,
                instructions=context.system_prompt,
                input=self._input_messages(context),
                max_output_tokens=context.max_output_tokens,
                store=False,
                stream=False,
            )
        except Exception as error:
            mapped = _map_openai_error(error)
            raise mapped from None

        response_status = _value(response, "status")
        if response_status != "completed":
            raise AIProviderError("ai_incomplete", budget_may_have_been_consumed=True)
        if _refusal_present(response):
            raise AIProviderError("ai_refusal", budget_may_have_been_consumed=True)
        text = _response_text(response)
        if not text:
            raise AIProviderError("ai_empty_response", budget_may_have_been_consumed=True)

        usage = _value(response, "usage")
        model = _value(response, "model")
        input_tokens = _usage_integer(usage, "input_tokens") if usage is not None else None
        output_tokens = _usage_integer(usage, "output_tokens") if usage is not None else None
        total_tokens = _usage_integer(usage, "total_tokens") if usage is not None else None
        cached_tokens = (
            _nested_usage_integer(usage, "input_tokens_details", "cached_tokens")
            if usage is not None
            else None
        )
        reasoning_tokens = (
            _nested_usage_integer(usage, "output_tokens_details", "reasoning_tokens")
            if usage is not None
            else None
        )
        if (
            not isinstance(model, str)
            or not model
            or input_tokens is None
            or output_tokens is None
            or total_tokens is None
            or total_tokens < input_tokens + output_tokens
        ):
            raise AIProviderError("ai_usage_unavailable", budget_may_have_been_consumed=True)
        if cached_tokens is not None and cached_tokens > input_tokens:
            raise AIProviderError("ai_usage_unavailable", budget_may_have_been_consumed=True)
        try:
            pricing = pricing_for(model)
            estimated_cost_microusd = calculate_cost_microusd(
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cached_tokens=cached_tokens or 0,
                model=model,
            )
        except ValueError:
            raise AIProviderError(
                "ai_model_unavailable", budget_may_have_been_consumed=True
            ) from None
        await self._moderate(text, output=True)
        return ProviderResult(
            text=text,
            usage={
                "provider": "openai",
                "model": model,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "cached_input_tokens": cached_tokens,
                "reasoning_tokens": reasoning_tokens,
                "total_tokens": total_tokens,
                "duration_ms": max(0, int((time.monotonic() - started) * 1000)),
                "completion_status": response_status,
                "estimated_cost_microusd": estimated_cost_microusd,
                "estimated_cost_currency": "USD",
                "pricing_version": pricing.pricing_version,
                "usage_provenance": "provider_response",
                "cost_input_provenance": (
                    "provider_cached_tokens"
                    if cached_tokens is not None
                    else "conservative_uncached_input"
                ),
            },
        )

    async def stream(self, context: ProviderContext) -> AsyncIterator[str]:
        result = await self.generate(context)
        yield result.text


def get_provider(settings: Settings) -> MockAIProvider | OpenAIAIProvider:
    provider = settings.ai_provider.lower()
    if provider == "mock":
        return MockAIProvider()
    if provider == "openai":
        return OpenAIAIProvider(settings)
    raise AIProviderError("ai_provider_unavailable")
