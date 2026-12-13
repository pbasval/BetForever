from __future__ import annotations

import json
from typing import Any

from pipeline.gemini_orch.client import generate
from pipeline.gemini_orch.pricing import DEFAULT_MODEL, PRO_MODEL

CONTEXT_SYSTEM = """Eres un analista de fútbol conciso. Extrae solo hechos recientes (lesiones, rotaciones, clima, motivación de copa, suspensiones) relevantes para el partido de HOY.
Responde JSON con claves: injuries (lista corta), notes (lista corta), motivation (string), confidence (0-1).
No inventes titulares. Si la búsqueda no confirma, omite el dato. Español."""

FORECAST_SYSTEM = """Eres un modelo de pronósticos de fútbol calibrado, no un hincha.
Debes devolver JSON con:
{
  "probs": {
    "1x2_home": 0-1, "1x2_draw": 0-1, "1x2_away": 0-1,
    "dc_1x": 0-1, "dc_12": 0-1, "dc_x2": 0-1,
    "ou_over_2_5": 0-1, "ou_under_2_5": 0-1,
    "btts_yes": 0-1, "btts_no": 0-1
  },
  "confidence": 0-1,
  "rationale": "máximo 60 palabras"
}
Las probs de 1X2 deben sumar ~1. O/U 2.5 deben sumar ~1. BTTS sí/no ~1.
No des edge artificial: sé conservador. Usa team_stats (propiedades por equipo), playbook y RAG.
Nunca uses ni inventes el marcador final del partido a pronosticar. No apuestes por intuición de marca."""

REVIEW_SYSTEM = """Revisas aciertos y errores de un modelo de apuestas. JSON:
{"lesson": "una frase accionable", "bias": "nombre corto del sesgo o null"}
Sé concreto. Español."""

WEEKLY_SYSTEM = """Actualizas un playbook de apuestas de fútbol. Entrada: métricas y lecciones.
Salida JSON: {"rules": ["...máximo 8 reglas cortas"], "biases": [{"name": "", "note": ""}]}
Prioriza los últimos 60-90 días. Español."""


def context_brief(
    match: dict[str, Any],
    *,
    allow_search: bool = True,
    team_stats: dict[str, Any] | None = None,
) -> dict[str, Any]:
    user = (
        f"Partido: {match.get('home')} vs {match.get('away')}\n"
        f"Liga: {match.get('league')} ({match.get('country')})\n"
        f"Kickoff Chile: {match.get('kickoff_chile')}\n"
    )
    if team_stats:
        user += f"Stats de equipos (previas, sin marcador de este partido): {json.dumps(team_stats, ensure_ascii=False)}\n"
    if allow_search:
        user += "Busca noticias de últimas 7-10 días: bajas, alineación probable, clima, copa vs liga. No busques ni uses el resultado final."
    else:
        user += "Modo ciego: sin búsqueda web. Usa solo team_stats y conocimiento general; confidence baja si faltan datos."

    if allow_search:
        result = generate(
            model=DEFAULT_MODEL,
            node="context",
            system=CONTEXT_SYSTEM,
            user=user,
            temperature=0.2,
            top_p=0.9,
            google_search=True,
            json_mode=True,
        )
        if result.get("ok"):
            return _merge_team_stats(result, team_stats)
    else:
        result = {"ok": False}

    # Sin search o fallback free-tier
    result = generate(
        model=DEFAULT_MODEL,
        node="context",
        system=CONTEXT_SYSTEM,
        user=user + "\nSin búsqueda web: responde solo con team_stats/conocimiento general y marca confidence baja.",
        temperature=0.2,
        top_p=0.9,
        google_search=False,
        json_mode=True,
    )
    return _merge_team_stats(result, team_stats)


def forecast_match(
    match: dict[str, Any],
    context: dict[str, Any],
    rag_snippets: list[str],
    playbook: dict[str, Any],
    use_pro: bool,
) -> dict[str, Any]:
    # Nunca enviar goles / result al modelo
    safe_context = dict(context or {})
    for banned in ("home_goals", "away_goals", "score", "result", "ft"):
        safe_context.pop(banned, None)
    user = json.dumps(
        {
            "match": {
                "home": match.get("home"),
                "away": match.get("away"),
                "league": match.get("league"),
                "kickoff_chile": match.get("kickoff_chile"),
                "odds": match.get("odds"),
            },
            "context": safe_context,
            "rag": rag_snippets,
            "playbook": playbook,
        },
        ensure_ascii=False,
    )
    # Pro 3.1 for top leagues; free-tier often has quota 0 → fallback to Flash 3.8.
    preferred = PRO_MODEL if use_pro else DEFAULT_MODEL
    result = generate(
        model=preferred,
        node="forecast",
        system=FORECAST_SYSTEM,
        user=user,
        temperature=0.3,
        top_p=0.9,
        google_search=False,
        json_mode=True,
    )
    if not result.get("ok") and preferred != DEFAULT_MODEL and _quota_or_not_found(result.get("error")):
        result = generate(
            model=DEFAULT_MODEL,
            node="forecast",
            system=FORECAST_SYSTEM,
            user=user,
            temperature=0.3,
            top_p=0.9,
            google_search=False,
            json_mode=True,
        )
    return result


def review_pick(pick: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    user = json.dumps({"pick": pick, "result": result}, ensure_ascii=False)
    return generate(
        model=DEFAULT_MODEL,
        node="review",
        system=REVIEW_SYSTEM,
        user=user,
        temperature=0.0,
        top_p=0.9,
        json_mode=True,
    )


def weekly_playbook(metrics: dict[str, Any], lessons: list[str]) -> dict[str, Any]:
    user = json.dumps({"metrics": metrics, "lessons": lessons[-40:]}, ensure_ascii=False)
    result = generate(
        model=PRO_MODEL,
        node="weekly_playbook",
        system=WEEKLY_SYSTEM,
        user=user,
        temperature=0.2,
        top_p=0.9,
        json_mode=True,
    )
    if not result.get("ok") and _quota_or_not_found(result.get("error")):
        result = generate(
            model=DEFAULT_MODEL,
            node="weekly_playbook",
            system=WEEKLY_SYSTEM,
            user=user,
            temperature=0.2,
            top_p=0.9,
            json_mode=True,
        )
    return result


def _merge_team_stats(result: dict[str, Any], team_stats: dict[str, Any] | None) -> dict[str, Any]:
    if team_stats and result.get("ok") and isinstance(result.get("data"), dict):
        result["data"]["team_stats"] = team_stats
    elif team_stats and not result.get("ok"):
        return {
            "ok": True,
            "data": {
                "injuries": [],
                "notes": ["contexto mínimo desde team_stats"],
                "motivation": "",
                "confidence": 0.35,
                "team_stats": team_stats,
            },
            "model": result.get("model"),
        }
    return result


def _quota_or_not_found(error: str | None) -> bool:
    text = (error or "").lower()
    return any(x in text for x in ("429", "resource_exhausted", "404", "not_found", "quota"))
