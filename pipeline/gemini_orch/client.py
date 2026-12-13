from __future__ import annotations

import json
import os
import re
from typing import Any

from pipeline.gemini_orch.pricing import cost_usd
from pipeline.gemini_orch.usage import record_call, spent_today_usd


def has_api_key() -> bool:
    return bool(os.environ.get("GEMINI_API_KEY", "").strip())


def generate(
    *,
    model: str,
    node: str,
    system: str,
    user: str,
    temperature: float,
    top_p: float,
    google_search: bool = False,
    json_mode: bool = True,
) -> dict[str, Any]:
    if not has_api_key():
        raise RuntimeError("GEMINI_API_KEY no configurada")

    from google import genai
    from google.genai import types

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"].strip())
    tools = None
    if google_search:
        tools = [types.Tool(google_search=types.GoogleSearch())]
    config_kwargs: dict[str, Any] = {
        "system_instruction": system,
        "temperature": temperature,
        "top_p": top_p,
    }
    if tools:
        config_kwargs["tools"] = tools
    elif json_mode:
        config_kwargs["response_mime_type"] = "application/json"

    try:
        response = client.models.generate_content(
            model=model,
            contents=user,
            config=types.GenerateContentConfig(**config_kwargs),
        )
        text = getattr(response, "text", None) or _concat_text(response)
        usage = getattr(response, "usage_metadata", None)
        prompt_tokens = int(getattr(usage, "prompt_token_count", 0) or 0)
        output_tokens = int(getattr(usage, "candidates_token_count", 0) or 0)
        usd = cost_usd(model, prompt_tokens, output_tokens)
        record_call(
            model=model,
            node=node,
            prompt_tokens=prompt_tokens,
            output_tokens=output_tokens,
            usd=usd,
            ok=True,
        )
        parsed = _parse_json(text) if json_mode else {"text": text}
        return {"ok": True, "data": parsed, "text": text, "usd": usd, "model": model}
    except Exception as exc:  # noqa: BLE001
        record_call(
            model=model,
            node=node,
            prompt_tokens=0,
            output_tokens=0,
            usd=0.0,
            ok=False,
            error=str(exc),
        )
        return {"ok": False, "error": str(exc), "data": None, "usd": 0.0, "model": model}


def embed_texts(texts: list[str], model: str = "gemini-embedding-001") -> list[list[float]]:
    if not texts:
        return []
    if not has_api_key():
        raise RuntimeError("GEMINI_API_KEY no configurada")
    from google import genai

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"].strip())
    vectors: list[list[float]] = []
    # batch small to keep payload modest
    for i in range(0, len(texts), 16):
        batch = texts[i : i + 16]
        result = client.models.embed_content(model=model, contents=batch)
        embs = getattr(result, "embeddings", None) or []
        for emb in embs:
            values = list(getattr(emb, "values", None) or emb)
            vectors.append([float(x) for x in values])
        prompt_tokens = sum(len(t.split()) for t in batch)  # fallback estimate
        usage = getattr(result, "usage_metadata", None)
        if usage and getattr(usage, "prompt_token_count", None):
            prompt_tokens = int(usage.prompt_token_count)
        usd = cost_usd(model, prompt_tokens, 0)
        record_call(
            model=model,
            node="embed",
            prompt_tokens=prompt_tokens,
            output_tokens=0,
            usd=usd,
            ok=True,
        )
    return vectors


def budget_ok(daily_budget: float) -> bool:
    return spent_today_usd() < daily_budget


def _concat_text(response: Any) -> str:
    parts = []
    for cand in getattr(response, "candidates", None) or []:
        content = getattr(cand, "content", None)
        for part in getattr(content, "parts", None) or []:
            if getattr(part, "text", None):
                parts.append(part.text)
    return "\n".join(parts)


def _parse_json(text: str) -> Any:
    text = (text or "").strip()
    if not text:
        return {}
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.S)
        if match:
            return json.loads(match.group(0))
        raise
