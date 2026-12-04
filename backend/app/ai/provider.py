import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass

from app.core.config import Settings


class AIProviderError(RuntimeError):
    def __init__(self, code: str = "ai_failure") -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class ProviderContext:
    character_name: str
    character_slug: str
    system_prompt: str
    recent_messages: tuple[tuple[str, str], ...]
    user_content: str
    max_output_tokens: int


class MockAIProvider:
    model = "nexusai-local-mock-v1"

    async def stream(self, context: ProviderContext) -> AsyncIterator[str]:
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
        for start in range(0, len(response), 24):
            await asyncio.sleep(0)
            yield response[start : start + 24]


def get_provider(settings: Settings) -> MockAIProvider:
    if settings.ai_provider.lower() != "mock":
        raise AIProviderError("ai_provider_unavailable")
    return MockAIProvider()
