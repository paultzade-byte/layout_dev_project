"""Прогони тренажера з історії (trainer_history.json у теці налаштувань): список і один прогін за номером.

    .venv/bin/python scripts/trainer_runs.py                     # останні 20 прогонів кожної клавіатури
    .venv/bin/python scripts/trainer_runs.py --last 50 --geometry corne_42
    .venv/bin/python scripts/trainer_runs.py --run 37            # прогін №37: усе + швидкість по словах
    .venv/bin/python scripts/trainer_runs.py --run 37 --json     # те саме машинно

Номер прогону (№) — той, що на графіку «Усі прогони» і в підписі «Останній прогін».
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import trainer  # noqa: E402

GEOMETRIES = ("generic_105_alpha", "generic_105_iso", "corne_42", "dactyl")
MODE_NAMES = {"words": "Слова", "ngrams": "Поєднання", "alternation": "Чергування", "rolls": "Перекати", "quotes": "Класика", "own": "Свій текст", "letters": "Літери"}


def _row(r: dict) -> str:
    when = datetime.fromtimestamp(r["t"]).strftime("%Y-%m-%d %H:%M")
    return (f"№{r['i']:<5} {when}  {MODE_NAMES.get(r['mode'], r['mode']):<10} {r['cpm']:>6.0f} зн/хв"
            f"  {r['acc']:>5.1f}%  {r['n']:>4} зн.")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--geometry", choices=GEOMETRIES, help="лише ця клавіатура (типово — обидві)")
    ap.add_argument("--last", type=int, default=20, help="скільки останніх прогонів показати")
    ap.add_argument("--run", type=int, help="номер прогону: показати його повністю")
    ap.add_argument("--json", action="store_true", help="вивід JSON")
    args = ap.parse_args(argv)
    found = 0
    for geometry in [args.geometry] if args.geometry else GEOMETRIES:
        hist = trainer.load_history(geometry)
        if args.run is not None:
            r = trainer.run_by_index(hist, args.run)
            if r is None:
                continue
            found += 1
            if args.json:
                print(json.dumps({"geometry": geometry, **r}, ensure_ascii=False))
            else:
                print(f"{geometry}: {_row(r)}")
                print("  " + trainer.last_run_caption(r))
                print("  по словах:", " ".join(f"{v:.0f}" for v in r["c"]) or "—")
            continue
        rows = hist[-args.last:] if args.last > 0 else hist
        if args.json:
            print(json.dumps({"geometry": geometry, "runs": rows}, ensure_ascii=False))
            continue
        print(f"{geometry}: {trainer.all_runs_caption(hist)}")
        for r in rows:
            print("  " + _row(r))
    if args.run is not None and not found:
        print(f"Прогону №{args.run} нема", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
