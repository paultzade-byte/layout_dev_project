"""Калібрувальний набір патернів для «Учня» (core/calibration.py).

    python scripts/calib_patterns.py --geometry corne_42 [--hand left|right]
                                     [--profile P.json] [--per-leaf 3] [--out set.json]

Без --out — друкує короткий підсумок (скільки патернів, покриття ваг).
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config.main_config import GEOMETRIES, start_layout, load_moves  # noqa: E402
from core import calibration, personal  # noqa: E402
from core.scorer import MovementScoringEngine  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--geometry", choices=sorted(GEOMETRIES), default="corne_42")
    parser.add_argument("--hand", choices=personal.HANDS)
    parser.add_argument("--profile")
    parser.add_argument("--per-leaf", type=int, default=calibration.PER_LEAF)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--out")
    args = parser.parse_args(argv)
    if args.profile or args.hand:
        profile = personal.load_profile(args.profile) if args.profile else personal.Personal()
        if args.hand:
            profile.hand.disabled = args.hand
        layout, moves, _ = personal.personal_setup(args.geometry, profile)
    else:
        layout, moves = start_layout(args.geometry), load_moves(args.geometry)
    engine = MovementScoringEngine(layout.keys, moves)
    data = calibration.build_set(engine, layout.keys, per_leaf=args.per_leaf, seed=args.seed)
    data["geometry"] = args.geometry
    data["hand_off"] = args.hand
    for pattern in data["patterns"]:     # заповнювач шару — не символ
        pattern["chars"] = ["" if personal.is_filler(c) else c for c in pattern["chars"]]
    print(f"{args.geometry}: {len(data['patterns'])} патернів, "
          f"~{len(data['patterns']) * data['repeats'] * 2 // 5 // 60 + 1} хв при 5 натисканнях/с")
    for leaf, n in sorted(data["coverage"].items()):
        print(f"  {leaf:42} {n}")
    if args.out:
        Path(args.out).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"записано: {args.out}")
    return data


if __name__ == "__main__":
    main()
