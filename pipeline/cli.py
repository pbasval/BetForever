from __future__ import annotations

import argparse
import json
from datetime import date

from pipeline.analyze import run_analyze, run_analyze_horizon
from pipeline.config import load_config, save_config
from pipeline.learn import run_learn
from pipeline.live_board import run_live_board
from pipeline.live_sample import run_live_sample
from pipeline.rag.store import compact
from pipeline.settle import run_settle
from pipeline.timeutil import chile_today
from pipeline.train import run_train


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="betforever")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_an = sub.add_parser("analyze", help="Analiza partidos del día y genera cupón")
    p_an.add_argument("--date", help="YYYY-MM-DD (Chile). Default: hoy Chile")
    p_an.add_argument(
        "--days",
        type=int,
        default=1,
        help="Horizonte en días Chile desde --date (default 1). Ej: 3 = hoy + 2 siguientes",
    )
    p_an.add_argument(
        "--leagues",
        help="Ids de alcance separados por coma (ej: premier_league,chile). Vacío = config actual.",
    )

    sub.add_parser("settle", help="Liquida cupones con resultados")
    sub.add_parser("learn", help="Playbook semanal + compactación RAG")
    p_tr = sub.add_parser("train", help="Train semanal ciego + stats por equipo")
    p_tr.add_argument("--lookback-days", type=int, default=7)
    p_tr.add_argument("--max-matches", type=int, default=24)
    sub.add_parser("compact-rag", help="Archiva chunks viejos del índice RAG")
    sub.add_parser("live-sample", help="Muestra: un partido en vivo del alcance + oportunidades")
    sub.add_parser("live-board", help="Snapshot en vivo de apuestas abiertas → data/live/board.json")

    args = parser.parse_args(argv)
    if args.cmd == "analyze":
        if getattr(args, "leagues", None):
            cfg = load_config()
            cfg["scope_leagues"] = [x.strip() for x in str(args.leagues).split(",") if x.strip()]
            save_config(cfg)
        day = date.fromisoformat(args.date) if args.date else chile_today()
        days = max(1, int(args.days or 1))
        if days > 1:
            result = run_analyze_horizon(day, days)
        else:
            result = run_analyze(day)
    elif args.cmd == "live-sample":
        result = run_live_sample()
    elif args.cmd == "live-board":
        result = run_live_board()
    elif args.cmd == "settle":
        result = run_settle()
    elif args.cmd == "learn":
        result = run_learn()
    elif args.cmd == "train":
        result = run_train(lookback_days=args.lookback_days, max_matches=args.max_matches)
    else:
        result = compact()
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
