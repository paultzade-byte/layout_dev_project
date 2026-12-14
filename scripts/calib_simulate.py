"""Віртуальна людина проходить калібратор: чи знаходить підгонка свідомо змінену вагу.

    python scripts/calib_simulate.py [--geometry corne_42] [--sessions 2] [--lines 45]
                                     [--leaf same_finger.vertical] [--factor 2.0] [--noise 0.15] [--seed 1]

Справжні ваги «людини» = стандартні, але --leaf × --factor. Час переходу:
log ms = log(базовий темп сесії) + τ·рядок/45 + α·штраф(справжні ваги) + шум. Оцінка 1–5 — від справжнього штрафу.
Друкує звіт core/calib_fit.report: що записалось, що ні і чому. Сесії — в різні дні.
"""

import argparse
import copy
import math
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config.main_config import load_moves, start_layout  # noqa: E402
from core import calib_fit, calib_session as cs, personal  # noqa: E402
from core.scorer import MovementScoringEngine  # noqa: E402

ALPHA = 0.08          # лог-часу на одиницю штрафу (штраф 1 → 4: +27% часу)
BASE_MS = 130
TAU = 0.05            # втома: +5% часу до кінця сесії
ERROR_RATE = 0.02


def simulate_session(session: dict, true_engine, rng: random.Random, noise: float, lines: int,
                     rating_noise: float = 0.4) -> dict:
    """Заповнити натискання й оцінки сесії так, ніби її друкувала людина зі справжніми вагами true_engine."""
    idx = true_engine._pos_index
    base = math.log(BASE_MS) + rng.gauss(0, 0.05)
    t = 0.0
    for ln in session["lines"][:lines]:
        for token in ln["tokens"]:
            t += 400
            seq = cs.expected(token)
            prev = None
            for pos in seq:
                if prev is not None:
                    cost = cs.transition_cost(true_engine, idx[prev], idx[pos])
                    t += math.exp(base + TAU * ln["index"] / cs.TOTAL_LINES + ALPHA * cost + rng.gauss(0, noise))
                if rng.random() < ERROR_RATE:
                    cs.feed(token, -1, int(t))
                    t += 250
                cs.feed(token, pos, int(t))
                prev = pos
        for ti in cs.pick_rated(ln["tokens"], rng):
            a, b = ln["tokens"][ti]["positions"]
            cost = (cs.transition_cost(true_engine, idx[a], idx[b]) + cs.transition_cost(true_engine, idx[b], idx[a])) / 2
            cs.rate(session, ln["index"], ti, max(1, min(5, round(5.5 - 0.6 * cost + rng.gauss(0, rating_noise)))))
    session["complete"] = lines >= cs.TOTAL_LINES
    return session


def run(geometry="corne_42", sessions=2, lines=cs.TOTAL_LINES, leaf="same_finger.vertical", factor=2.0,
        noise=0.15, seed=1, hand_off=None):
    """(звіт, стандартна вага leaf) після `sessions` симульованих сесій у різні дні."""
    if hand_off:
        layout, moves, _ = personal.personal_setup(geometry, personal.Personal(
            hand=personal.HandProfile(disabled=hand_off)))
    else:
        layout, moves = start_layout(geometry), load_moves(geometry)
    engine = MovementScoringEngine(layout.keys, moves)
    true_moves = copy.deepcopy(moves)
    node, name = personal._leaf(true_moves, leaf)
    node[name] = node[name] * factor
    true_engine = MovementScoringEngine(layout.keys, true_moves)
    rng = random.Random(seed)
    done = []
    for i in range(sessions):
        s = cs.new_session(engine, layout.keys, geometry, hand_off, seed=seed * 100 + i,
                           now=datetime(2026, 12, 14) + timedelta(days=i))
        done.append(simulate_session(s, true_engine, rng, noise, lines))
    return calib_fit.report(done, engine), engine.moves_value(leaf)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--geometry", default="corne_42")
    ap.add_argument("--sessions", type=int, default=2)
    ap.add_argument("--lines", type=int, default=cs.TOTAL_LINES)
    ap.add_argument("--leaf", default="same_finger.vertical")
    ap.add_argument("--factor", type=float, default=2.0)
    ap.add_argument("--noise", type=float, default=0.15)
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args(argv)
    rep, prior = run(args.geometry, args.sessions, args.lines, args.leaf, args.factor, args.noise, args.seed)
    line = rep["line"]
    if line:
        print(f"пряма: α = {line['alpha']:.3f} ± {line['alpha_se']:.3f} (справжня {ALPHA}), "
              f"τ = {line['tau']:.3f} (справжня {TAU}), розкид φ = {line['phi']:.2f}")
    print(f"змінено: {args.leaf} {prior:.3g} → {prior * args.factor:.3g} (×{args.factor})")
    for r in rep["rows"]:
        mark = "◀" if r["leaf"] == args.leaf else " "
        print(f"{mark} {r['leaf']:36} {r['prior']:6.3g} → {r['new']:6.3g}  ДІ [{r['ci95'][0]:.3g}; {r['ci95'][1]:.3g}]"
              f"  n={r['n']:4}  днів={r['days']}  {r['status']}")
    for q in rep["questions"]:
        print("? " + q["text"])
    return rep


if __name__ == "__main__":
    main()
