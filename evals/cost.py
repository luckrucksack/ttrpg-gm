"""What a recorded run cost, from the token counts the model reported.

Prices are per million tokens, as OpenRouter publishes them, read on 2026-12-21
from `https://openrouter.ai/api/v1/models`. A model with no entry here, or a
response that reports no token counts, is reported as unpriced rather than priced
at zero: a number nobody published is not a cost of nothing.
"""
from __future__ import annotations

#: model id -> (USD per million input tokens, USD per million output tokens)
PRICES: dict[str, tuple[float, float]] = {
    "deepseek/deepseek-v4.1-flash": (0.13, 0.59),
}
PRICES_READ_ON = "2026-12-21"


def tokens(usage: dict) -> tuple[int | None, int | None]:
    """(prompt, completion) tokens out of a usage block, None where it is silent."""
    prompt = usage.get("prompt_tokens")
    completion = usage.get("completion_tokens")
    return (
        int(prompt) if prompt is not None else None,
        int(completion) if completion is not None else None,
    )


def estimate(model: str, usage: dict) -> float | None:
    """USD for one call, or None when the price or the token counts are missing."""
    price = PRICES.get(model)
    if price is None:
        return None
    prompt, completion = tokens(usage)
    if prompt is None or completion is None:
        return None
    return prompt / 1_000_000 * price[0] + completion / 1_000_000 * price[1]


def describe(model: str, usage: dict) -> str:
    """One line: tokens in, tokens out, and the money they cost."""
    prompt, completion = tokens(usage)
    counted = (f"{prompt:,} in / {completion:,} out"
               if prompt is not None and completion is not None
               else "tokens not reported")
    cost = estimate(model, usage)
    return f"{counted}, {'$%.4f' % cost if cost is not None else 'unpriced'}"
