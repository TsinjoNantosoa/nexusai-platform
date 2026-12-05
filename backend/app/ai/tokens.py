import math


def estimate_text_tokens(value: str) -> int:
    """Return a conservative deterministic estimate without sending text remotely.

    The provider's tokenizer is intentionally not bundled in the application. Four
    UTF-8 bytes per token is a conservative bound for the supported multilingual
    input guard; this value is never used as provider-reported usage.
    """

    return max(1, math.ceil(len(value.encode("utf-8")) / 4))


def estimate_messages_tokens(messages: tuple[tuple[str, str], ...]) -> int:
    return sum(estimate_text_tokens(content) + 4 for _role, content in messages)
