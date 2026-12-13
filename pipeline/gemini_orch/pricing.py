"""Approximate USD rates per 1M tokens (update here if Gemini pricing changes)."""

RATES: dict[str, dict[str, float]] = {
    # Free-tier usage may be $0; paid intro rates used for cost estimates.
    "gemini-3.8-flash": {"input": 0.75, "output": 3.75},
    "gemini-3.1-pro-preview": {"input": 2.00, "output": 12.00},
    "gemini-embedding-001": {"input": 0.15, "output": 0.0},
    "text-embedding-004": {"input": 0.15, "output": 0.0},
}

DEFAULT_MODEL = "gemini-3.8-flash"
PRO_MODEL = "gemini-3.1-pro-preview"


def cost_usd(model: str, prompt_tokens: int, output_tokens: int) -> float:
    rates = RATES.get(model) or RATES[DEFAULT_MODEL]
    return (prompt_tokens / 1_000_000) * rates["input"] + (output_tokens / 1_000_000) * rates["output"]
