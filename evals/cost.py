"""What a recorded run cost, from the token counts the model reported.

Prices are per million tokens, as OpenRouter publishes them, read on 2026-12-21
from `https://openrouter.ai/api/v1/models`. A model with no entry here is
reported as unpriced rather than priced at zero: a number nobody published is
not a cost of nothing.
"""
from __future__ import annotations

#: model id -> (USD per million input tokens, USD per million output tokens)
PRICES: dict[str, tuple[float, float]] = {
    "deepseek/deepseek-v4.1-flash": (0.13, 0.59),
}
PRICES_READ_ON = "2026-12-21"


def tokens(usage: dict) -> tuple[int, int]:
    """(prompt, completion) tokens out of a usage block, zeros when it is silent."""
    return int(usage.get("prompt_tokens") or 0), int(usage.get("completion_tokens") or 0)


def estimate(model: str, usage: dict) -> float | None:
    """USD for one call, or None when the model has no published price here."""
    price = PRICES.get(model)
    if price is None:
        return None
    prompt, completion = tokens(usage)
    return prompt / 1_000_000 * price[0] + completion / 1_000_000 * price[1]


def describe(model: str, usage: dict) -> str:
    """One line: tokens in, tokens out, and the money they cost."""
    prompt, completion = tokens(usage)
    cost = estimate(model, usage)
    money = f"${cost:.4f}" if cost is not None else "unpriced"
    return f"{prompt:,} in / {completion:,} out, {money}"
