from decimal import Decimal

import pytest
from app.ai.pricing import (
    calculate_cost_microusd,
    estimate_cost_microusd,
    pricing_for,
    usd_to_microusd,
)


def test_pricing_uses_integer_microdollars_and_cached_input_rate() -> None:
    assert calculate_cost_microusd(
        input_tokens=1000,
        output_tokens=100,
        cached_tokens=200,
        model="gpt-5-mini",
    ) == 405
    assert estimate_cost_microusd(
        max_context_tokens=4096,
        max_output_tokens=1024,
        model="gpt-5-mini",
    ) == 3072
    assert usd_to_microusd(Decimal("0.000001")) == 1


def test_pricing_rejects_invalid_token_counts_and_models() -> None:
    with pytest.raises(ValueError):
        calculate_cost_microusd(
            input_tokens=1,
            output_tokens=1,
            cached_tokens=2,
            model="gpt-5-mini",
        )
    with pytest.raises(ValueError):
        pricing_for("arbitrary-model")


def test_deprecated_model_status_is_explicit() -> None:
    assert pricing_for("gpt-5-mini").deprecated is True
    assert pricing_for("gpt-5.4-mini").deprecated is False


def test_current_model_snapshot_uses_alias_pricing() -> None:
    assert pricing_for("gpt-5.4-mini-2026-03-17") == pricing_for("gpt-5.4-mini")
