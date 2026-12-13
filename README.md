# BetForever

App personal de análisis diario de fútbol: genera un **cupón compatible con casas chilenas**, liquida resultados y se calibra sola. Corre en **GitHub Actions** (sin tu PC) y se administra en **GitHub Pages**.

No garantiza ganancias. Solo apuesta cuando hay **valor** vs la cuota; el monto varía con **Quarter Kelly**. Si no hay valor, el cupón del día puede ir vacío.

## Qué hace

1. ~07:00 hora Chile: descarga fixtures + cuotas, filtra candidatos, Gemini (Flash/Pro + Google Search) analiza, escribe el cupón en `data/coupons/`.
2. Cada 4 h: liquida partidos terminados y actualiza bankroll si marcaste la apuesta como **colocada**.
3. Lunes: compacta el RAG y actualiza el playbook de sesgos.

## Setup

1. Sube este repo a GitHub.
2. **Settings → Pages → Source: GitHub Actions**.
3. Secrets (Settings → Secrets and variables → Actions):
   - `GEMINI_API_KEY` (**obligatoria** para picks)
   - `FOOTBALL_API_KEY` (API-Football / API-Sports, recomendada, plan free)
   - `ODDS_API_KEY` (The Odds API, recomendada, plan free)
   - opcional `FOOTBALL_DATA_TOKEN` (football-data.org) como fallback
4. En el admin (**Ajustes**), pega un **PAT fine-grained** con permiso de contenido en este repo (se guarda solo en `localStorage`, no en Git). Sirve para cambiar bankroll, kill switch y marcar picks colocados.

Bankroll inicial: **$5.000 CLP** en [`data/config.json`](data/config.json). Cámbialo en la web cuando subas el fondo.

## Staking (recomendado)

- Kelly × 0,25, tope 3% por apuesta y 8% del bankroll en el día.
- Mínimo $100 CLP.
- Martingala prohibida.
- Kill switch automático si drawdown ≥ 25% o yield 30 días ≤ −10%.

## Local

```bash
python -m pip install -r requirements.txt
python -m pytest -q
python -m pipeline analyze
python -m pipeline settle
python -m pipeline learn
```

Admin:

```bash
cd app
npm install
npm run dev
```

## Costos de IA

El admin muestra USD gastados (aprox.) por día/mes/modelo a partir de `data/usage/summary.json`. Presupuesto blando diario: `daily_budget_usd` (0.40 por defecto).

## Disclaimer

Herramienta personal. +18. No es consejo financiero. Las apuestas implican riesgo de pérdida.
