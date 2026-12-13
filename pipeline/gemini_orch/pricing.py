"""Approximate USD rates per 1M tokens (update here if Gemini pricing changes)."""

RATES: dict[str, dict[str, float]] = {
    # Introductory paid rates through 2026-12-31; free-tier usage may be $0.
    "gemini-3.8-flash": {"input": 0.75, "output": 3.75},
    "gemini-2.0-flash": {"input": 0.10, "output": 0.40},
    "gemini-2.5-flash": {"input": 0.15, "output": 0.60},
    "gemini-2.5-flash-lite": {"input": 0.075, "output": 0.30},
    "gemini-2.5-pro": {"input": 1.25, "output": 10.0},
    "gemini-embedding-001": {"input": 0.15, "output": 0.0},
    "text-embedding-004": {"input": 0.15, "output": 0.0},
}

DEFAULT_MODEL = "gemini-3.8-flash"


def cost_usd(model: str, prompt_tokens: int, output_tokens: int) -> float:
    rates = RATES.get(model) or RATES[DEFAULT_MODEL]
    return (prompt_tokens / 1_000_000) * rates["input"] + (output_tokens / 1_000_000) * rates["output"]
