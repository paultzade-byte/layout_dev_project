"""Оптимізація без GUI: один прогін SA для геометрії, друк розкладки і штрафу.

    python main.py [--geometry corne_42|generic_105_alpha] [--iterations N]
                   [--seed S] [--out LAYOUT.json]
                   [--hand left|right] [--profile PROFILE.json]

--hand — вимкнути руку (однією рукою, літери, що не влізли, — на шарах);
--profile — персональний профіль (рука + ваги «Учня», core/personal.py,
docs/PERSONAL_FORMAT.md); --hand перекриває hand.disabled профілю.

Важкі прогони — під квотою CPU через cgroup (див. CLAUDE.md):
    systemd-run --user --scope -q -p CPUQuota=60% nice -n 10 \
      env OPENBLAS_NUM_THREADS=1 .venv/bin/python main.py ...
--out пише у форматі Rec>>.
GUI: python -m uiux.app
"""

import argparse
import json
import sys
import time

from config.main_config import DEFAULT_GEOMETRY, GEOMETRIES, MUTATOR_CONFIG, STATISTIC, geometry_config, load_moves
from core.layout_factory import build_layout
from core.mutator import MISSING_FINGER_STARTS, LayoutOptimizerSA
from core import personal
from core.scorer import MovementScoringEngine

SCORE_SCALE = 1e8  # та сама шкала, що в GUI і scripts/


def grid(layout) -> str:
    rows = {}
    for key in layout.keys:
        if key.layer:      # шари — окремими блоками нижче
            continue
        rows.setdefault(key.row, {}).setdefault(key.hand.value, []).append(key)
    lines = []
    for row in sorted(rows):
        halves = [" ".join(k.char or "·" for k in sorted(rows[row].get(hand, []), key=lambda k: k.col))
                  for hand in ("left", "right")]
        lines.append(f"  {halves[0]:>24}    {halves[1]}")
    for layer in sorted({k.layer for k in layout.keys if k.layer}):
        lines.append(f"  шар {layer + 1} (утримуй клавішу шару):")
        on_layer = [k for k in layout.keys if k.layer == layer]
        for row in sorted({k.row for k in on_layer}):
            chars = " ".join("·" if not k.char or personal.is_filler(k.char) else k.char
                             for k in sorted((k for k in on_layer if k.row == row), key=lambda k: k.col))
            lines.append(f"  {chars:>24}")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--geometry", choices=sorted(GEOMETRIES), default=DEFAULT_GEOMETRY)
    parser.add_argument("--iterations", type=int, default=20000)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--out", help="куди записати розкладку (формат Rec>>)")
    parser.add_argument("--hand", choices=personal.HANDS, help="вимкнути цю руку (друк однією)")
    parser.add_argument("--profile", help="персональний профіль JSON (рука + ваги)")
    args = parser.parse_args(argv)
    if args.iterations < 1:
        # інакше ValueError з run_optimization — сирим traceback
        sys.exit(f"помилка: --iterations має бути не менше 1, а не {args.iterations}")

    if args.profile or args.hand:
        try:
            profile = personal.load_profile(args.profile) if args.profile else personal.Personal()
            if args.hand:
                profile.hand.disabled = args.hand
            layout, moves, derived = personal.personal_setup(args.geometry, profile)
        except (OSError, ValueError) as error:
            sys.exit(f"помилка профілю: {error}")
        starts = MISSING_FINGER_STARTS if personal.has_missing_finger(derived) else 1
    else:
        starts = 1
        moves = load_moves(args.geometry)
        layout = build_layout(geometry_config(args.geometry))
    config = dict(MUTATOR_CONFIG, seed=args.seed if args.seed is not None else int(time.time() * 1000) % 2**32)

    engine = MovementScoringEngine(layout.keys, moves).prepare_statistics(STATISTIC)
    start = engine.score().total_penalty / SCORE_SCALE

    optimizer = LayoutOptimizerSA(layout, STATISTIC, moves, config=config)
    best = optimizer.run_multistart(layout, args.iterations, starts)
    score = engine.update_layout(best.keys).score().total_penalty / SCORE_SCALE

    print(f"{args.geometry}: штраф {start:.2f} -> {score:.2f} ({args.iterations} ітерацій, seed {config['seed']})")
    print(grid(best))
    if args.out:
        data = [{"position_id": k.position_id, "char": "" if personal.is_filler(k.char) else k.char,
                 "is_frozen": k.is_frozen, **({"layer": k.layer} if k.layer else {})} for k in best.keys]
        try:
            with open(args.out, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except OSError as error:
            sys.exit(f"помилка: не вдалося записати {args.out}: {error}")
        print(f"записано: {args.out}")
    return best, score


if __name__ == "__main__":
    main()
