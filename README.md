# BetForever

App personal de análisis diario de fútbol: genera un **cupón compatible con casas chilenas**, liquida resultados y se calibra sola. Corre en **GitHub Actions** (sin tu PC) y se ve en **GitHub Pages**.

Abrís la web solo para **ver sugerencias**. Los jobs corren solos; no hace falta pulsar botones cada día.

No garantiza ganancias. Prioriza valor vs la cuota (Quarter Kelly). Si el edge es bajo, igual puede haber una sugerencia marcada como **conservadora**. Si no hay partidos con cuotas futuros, el día puede quedar vacío y la UI destaca la próxima sugerencia.

## Qué hace (automático)

| Job | Cuándo (Chile, aprox.) | Qué |
|-----|------------------------|-----|
| Análisis | 07:00 y 12:00 | Fixtures + cuotas, analiza hoy + 2 días → `data/coupons/` |
| Liquidación | 23:30 | Cierra picks terminados y actualiza bankroll si marcaste **Ya la aposté** |
| Entrenar / aprender | Domingos 08:00 | Simulación ciega + stats equipos + playbook |

Si activás **Pausar** en Sistema (`kill_switch`), el análisis escribe cupones `paused` sin gastar Gemini.

## Cómo usarla

1. Abrí Pages → **Sugerencias**.
2. Elegí Hoy / Mañana / Pasado mañana.
3. Copiá el slip a tu casa (Betano, Superbet, etc.) y apostá a mano.
4. (Opcional) **Ya la aposté** — requiere PAT en **Más → Sistema**.
5. Durante el partido: **En vivo** (token BSD en Sistema) para marcador, stats y si conviene cashout.

Si en Pages el navegador bloquea BSD por CORS, usá el mismo token en local (`npm run dev` ya proxea `/bsd-api`) o un Worker mínimo que reenvíe a `sports.bzzoiro.com`.

Operación rara (forzar análisis, liquidar, entrenar, pausar, bankroll) vive en **Más → Sistema**, con texto que explica cada botón.

## Setup

1. Subí este repo a GitHub.
2. **Settings → Pages → Source: GitHub Actions**.
3. Secrets (Settings → Secrets and variables → Actions):
   - `GEMINI_API_KEY` (**obligatoria** para picks)
   - `FOOTBALL_API_KEY` (API-Football / API-Sports, recomendada)
   - `BSD_API_KEY` ([BSD Football API](https://sports.bzzoiro.com/) — cuotas consensus gratis)
   - opcional `FOOTBALL_DATA_TOKEN` (football-data.org) como fallback
4. En **Sistema**, pegá:
   - un **PAT fine-grained** (solo en `localStorage`) con Contents + Actions si querés marcar apuestas o forzar jobs
   - el mismo **token BSD** para la sección **En vivo** (marcador, stats y consejo de cashout en el navegador)

Bankroll inicial: **$5.000 CLP** en [`data/config.json`](data/config.json).

## Staking

- Kelly × 0,25, tope 3% por apuesta y 8% del bankroll en el día.
- Mínimo $50 CLP (config).
- Umbral de valor ~1,5%; debajo de eso puede salir pick **conservadora**.
- Kill switch automático si drawdown ≥ 25% o yield 30 días ≤ −10%.

## Costos de IA

Presupuesto blando diario: `daily_budget_usd` (0.40 por defecto). El pipeline usa Flash por defecto, Search solo en ligas top, y cachea contexto por partido/día para el segundo run. Detalle en **Más → Costos**.

## Local

```bash
python -m pip install -r requirements.txt
python -m pytest -q
python -m pipeline analyze --days 3
python -m pipeline analyze --leagues premier_league,chile --days 1
python -m pipeline live-sample
python -m pipeline settle
python -m pipeline train --lookback-days 7
python -m pipeline learn
```

En la web: elegí **alcance de ligas** en Sugerencias (se guarda en `data/config.json`). El análisis solo pide cuotas de esas ligas. El cupón puede incluir **combinadas** (mismo partido o multi) si el edge/confianza lo justifican. **Sistema → Muestra en vivo** genera oportunidades sobre un partido en curso del alcance.

Admin / UI:

```bash
cd app
npm install
npm run dev
```

## Disclaimer

Herramienta personal. +18. No es consejo financiero. Las apuestas implican riesgo de pérdida.
