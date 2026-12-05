from dataclasses import dataclass
from decimal import ROUND_CEILING, Decimal

MICRO_USD_PER_USD = Decimal("1000000")
TOKENS_PER_MILLION = Decimal("1000000")


@dataclass(frozen=True)
class ModelPricing:
    input_usd_per_million: Decimal
    cached_input_usd_per_million: Decimal
    output_usd_per_million: Decimal
    pricing_version: str
    deprecated: bool = False


SUPPORTED_OPENAI_MODELS: dict[str, ModelPricing] = {
    "gpt-5-mini": ModelPricing(
        input_usd_per_million=Decimal("0.25"),
        cached_input_usd_per_million=Decimal("0.025"),
        output_usd_per_million=Decimal("2.00"),
        pricing_version="openai-pricing-2026-12-04",
        deprecated=True,
    ),
    "gpt-5.4-mini": ModelPricing(
        input_usd_per_million=Decimal("0.75"),
        cached_input_usd_per_million=Decimal("0.075"),
        output_usd_per_million=Decimal("4.50"),
        pricing_version="openai-pricing-2026-12-04",
    ),
}

OPENAI_MODEL_PRICING_ALIASES: dict[str, str] = {
    "gpt-5.4-mini-2026-03-17": "gpt-5.4-mini",
}


def pricing_for(model: str) -> ModelPricing:
    model = OPENAI_MODEL_PRICING_ALIASES.get(model, model)
    try:
        return SUPPORTED_OPENAI_MODELS[model]
    except KeyError as error:
        raise ValueError("Model is not in the approved pricing catalogue") from error


def usd_to_microusd(amount: Decimal) -> int:
    if amount < 0:
        raise ValueError("USD amount cannot be negative")
    return int((amount * MICRO_USD_PER_USD).to_integral_value(rounding=ROUND_CEILING))


def calculate_cost_microusd(
    *,
    input_tokens: int,
    output_tokens: int,
    cached_tokens: int,
    model: str,
) -> int:
    if min(input_tokens, output_tokens, cached_tokens) < 0:
        raise ValueError("Token counts cannot be negative")
    if cached_tokens > input_tokens:
        raise ValueError("Cached tokens cannot exceed input tokens")
    pricing = pricing_for(model)
    uncached_tokens = input_tokens - cached_tokens
    cost = (
        Decimal(uncached_tokens) * pricing.input_usd_per_million
        + Decimal(cached_tokens) * pricing.cached_input_usd_per_million
        + Decimal(output_tokens) * pricing.output_usd_per_million
    ) / TOKENS_PER_MILLION
    return usd_to_microusd(cost)


def estimate_cost_microusd(
    *, max_context_tokens: int, max_output_tokens: int, model: str
) -> int:
    return calculate_cost_microusd(
        input_tokens=max_context_tokens,
        output_tokens=max_output_tokens,
        cached_tokens=0,
        model=model,
    )
