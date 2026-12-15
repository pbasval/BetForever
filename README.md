# BetForever

App personal de análisis diario de fútbol: genera un **cupón compatible con casas chilenas**, liquida resultados y se calibra sola. Corre en **GitHub Actions** (sin tu PC) y se ve en **GitHub Pages**.

Abrís la web solo para **ver sugerencias**. No hay que pegar PAT ni token BSD en la app: las APIs viven como **secrets de Actions**. La vista se actualiza sola y (con `auto_mark_placed`) el tracking de bankroll no pide «Ya la aposté».

No garantiza ganancias. Prioriza valor vs la cuota (Quarter Kelly). Si el edge es bajo, igual puede haber una sugerencia marcada como **conservadora**. Si no hay partidos con cuotas futuros, el día puede quedar vacío y la UI destaca la próxima sugerencia.

## Qué hace (automático)

| Job | Cuándo (Chile, aprox.) | Qué |
|-----|------------------------|-----|
| Análisis | 07:00, 12:00 y 18:00 | Fixtures + cuotas, analiza hoy + 2 días → `data/coupons/` (marca colocadas si `auto_mark_placed`) |
| Liquidación | 15:00, 20:00 y 23:30 | Cierra picks terminados y actualiza bankroll |
| Muestra en vivo + board | cada ~2 h ≈15:00–23:00 | Oportunidades live + `data/live/board.json` (marcador/stats/cashout para En vivo) |
| Entrenar / aprender | Domingos 08:00 | Simulación ciega + stats equipos + playbook |

La UI hace poll de `manifest.json` cada ~2 min y recarga cuando hay datos nuevos.

Si activás **Pausar** (`kill_switch` en `data/config.json`), el análisis escribe cupones `paused` sin gastar Gemini.

Los crons están en UTC asumiendo Chile UTC−3 (verano). Si cambia el DST, ajustá los YAML en `.github/workflows/`.

## Cómo usarla

1. Abrí Pages → **Sugerencias** (se actualiza sola).
2. Elegí Hoy / Mañana / Pasado mañana.
3. Si querés seguir una sugerencia, copiá el slip y apostá a mano en tu casa.
4. Con **auto-marcado** (default): no hace falta marcar nada en la web.
5. **En vivo** lee el board publicado por Actions (secret `BSD_API_KEY`); no pegás token en el navegador.

Admin raro (pausar, bankroll, alcance de ligas, forzar jobs): editá [`data/config.json`](data/config.json) en el repo o dispará workflows desde la pestaña **Actions** de GitHub. **Más → Sistema** solo muestra estado y links.

## Setup

1. Subí este repo a GitHub.
2. **Settings → Pages → Source: GitHub Actions**.
3. Secrets (Settings → Secrets and variables → Actions):
   - `GEMINI_API_KEY` (**obligatoria** para picks)
   - `FOOTBALL_API_KEY` (API-Football / API-Sports, recomendada)
   - `BSD_API_KEY` ([BSD Football API](https://sports.bzzoiro.com/) — cuotas consensus + En vivo vía jobs)
   - opcional `FOOTBALL_DATA_TOKEN` (football-data.org) como fallback

No configures nada en la web. El build de Pages inyecta `VITE_GITHUB_REPO` solo para leer `data/` desde el repo.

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
python -m pipeline live-board
python -m pipeline settle
python -m pipeline train --lookback-days 7
python -m pipeline learn
```

Admin / UI:

```bash
cd app
npm install
npm run dev
```

## Disclaimer

Herramienta personal. +18. No es consejo financiero. Las apuestas implican riesgo de pérdida.
