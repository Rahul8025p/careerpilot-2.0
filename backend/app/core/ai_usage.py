"""Token usage tracking and estimated USD cost calculation for AI operations."""

import contextvars
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Dict, Iterator, List, Tuple

from app.core.logging import get_logger

logger = get_logger(__name__)

# Approximate USD prices per 1,000,000 tokens: (input_per_1m, output_per_1m)
MODEL_PRICING_PER_1M: Dict[str, Tuple[float, float]] = {
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "gpt-4.1-mini": (0.40, 1.60),
    "text-embedding-3-small": (0.02, 0.00),
    "text-embedding-3-large": (0.13, 0.00),
    "gemini-2.0-flash": (0.10, 0.40),
    "gemini-2.5-flash": (0.30, 2.50),
    "gemini-3.5-flash-lite": (0.10, 0.40),
    "gemini-embedding-001": (0.15, 0.00),
}

_DEFAULT_PRICING = (0.20, 0.80)


@dataclass(frozen=True)
class UsageEvent:
    """Single LLM or embedding API usage measurement."""

    model: str
    call_type: str  # "chat" | "embedding"
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    estimated_cost_usd: float


_usage_collector_var: contextvars.ContextVar[List[UsageEvent] | None] = (
    contextvars.ContextVar("ai_usage_collector", default=None)
)


def estimate_cost_usd(
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
) -> float:
    """Estimate USD cost from token counts using configured model rates."""
    normalized = model.strip().lower().removeprefix("models/")
    input_rate, output_rate = MODEL_PRICING_PER_1M.get(
        normalized, _DEFAULT_PRICING
    )
    cost = (prompt_tokens / 1_000_000) * input_rate + (
        completion_tokens / 1_000_000
    ) * output_rate
    return round(cost, 8)


def record_usage_event(
    *,
    model: str,
    call_type: str,
    prompt_tokens: int,
    completion_tokens: int,
    total_tokens: int | None = None,
) -> UsageEvent:
    """Log and emit an AI usage event into the active usage_scope (if any)."""
    resolved_total = (
        total_tokens
        if total_tokens is not None
        else prompt_tokens + completion_tokens
    )
    cost = estimate_cost_usd(model, prompt_tokens, completion_tokens)
    event = UsageEvent(
        model=model,
        call_type=call_type,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=resolved_total,
        estimated_cost_usd=cost,
    )
    logger.info(
        "AI usage: call_type=%s model=%s prompt_tokens=%d completion_tokens=%d total_tokens=%d estimated_cost_usd=%.6f",
        call_type,
        model,
        prompt_tokens,
        completion_tokens,
        resolved_total,
        cost,
    )

    collector = _usage_collector_var.get()
    if collector is not None:
        collector.append(event)
    return event


@contextmanager
def collect_ai_usage() -> Iterator[List[UsageEvent]]:
    """Context manager capturing all AI usage events emitted within its scope."""
    events: List[UsageEvent] = []
    token = _usage_collector_var.set(events)
    try:
        yield events
    finally:
        _usage_collector_var.reset(token)
