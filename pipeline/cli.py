from __future__ import annotations

import argparse
import json
from datetime import date

from pipeline.analyze import run_analyze
from pipeline.learn import run_learn
from pipeline.rag.store import compact
from pipeline.settle import run_settle
from pipeline.timeutil import chile_today


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="betforever")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_an = sub.add_parser("analyze", help="Analiza partidos del día y genera cupón")
    p_an.add_argument("--date", help="YYYY-MM-DD (Chile). Default: hoy Chile")

    sub.add_parser("settle", help="Liquida cupones con resultados")
    sub.add_parser("learn", help="Playbook semanal + compactación RAG")
    sub.add_parser("compact-rag", help="Archiva chunks viejos del índice RAG")

    args = parser.parse_args(argv)
    if args.cmd == "analyze":
        day = date.fromisoformat(args.date) if args.date else chile_today()
        result = run_analyze(day)
    elif args.cmd == "settle":
        result = run_settle()
    elif args.cmd == "learn":
        result = run_learn()
    else:
        result = compact()
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
