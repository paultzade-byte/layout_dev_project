"""Порівняння розкладок на звичайній (ANSI) клавіатурі в числах артефакту
«ЙЦУКЕН проти нашої»: загальний штраф (ЙЦУКЕН = 100), частка натискань
на домашньому ряду, штраф 10 найдорожчих біграм ЙЦУКЕН, компоненти.

    systemd-run --user --scope -q -p CPUQuota=60% -p MemoryMax=2G nice -n 10 \\
        .venv/bin/python scripts/compare_ansi.py [ще.json ...] [--corne-scissors] [--json OUT]

Завжди: ЙЦУКЕН (`default` позицій) і наша «Звичайна» A (config/layout_standard_A.json). Додаткові файли — аргументами.
--corne-scissors — «ножиці» як у moves.yaml Corne (ring_over_middle 1.62,
ring_curl_ratio 1.0, curl_keeps_bonus 0) — щоб побачити їхній внесок окремо.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, ".")
from config.main_config import STATISTIC, geometry_config, load_moves  # noqa: E402
from core.layout_factory import build_layout  # noqa: E402
from core.scorer import MovementScoringEngine  # noqa: E402

GEOMETRY = "generic_105_alpha"

FIELDS = (
    "base_effort", "sfb_penalty", "sfs_penalty", "double_tap_penalty",
    "oht_inward_penalty", "oht_outward_penalty", "oht_awkward_penalty",
    "hand_run_penalty", "finger_load_penalty", "skipgram_same_finger_penalty",
    "skipgram_same_hand_penalty", "finger_alternation_penalty", "roll_row_penalty",
    "row_shape_penalty", "stretch_penalty",
)


def layouts(extra):
    geometry = geometry_config(GEOMETRY)
    out = {"ЙЦУКЕН": build_layout(geometry)}
    for path in ["config/layout_standard_A.json", *extra]:
        lay = build_layout(geometry)
        chars = {d["position_id"]: d["char"] for d in json.load(open(path, encoding="utf-8"))}
        for k in lay.keys:
            k.char = chars.get(k.position_id, k.char)
        name = "A" if path.endswith("layout_standard_A.json") else Path(path).stem
        out[name] = lay
    return out


def bigram_costs(engine):
    fam = engine._families["bigrams"]
    contrib = fam.total[fam.code(fam.keys)] * fam.weight
    return {"".join(engine.chars[i] for i in fam.keys[:, j]): float(contrib[j])
            for j in range(fam.keys.shape[1])}


def home_share(layout):
    uni = STATISTIC["unigrams"]
    letters = [k for k in layout.keys if len(k.char) == 1 and k.char.isalpha()]
    total = sum(uni.get(k.char, 0.0) for k in letters)
    return 100.0 * sum(uni.get(k.char, 0.0) for k in letters if k.row == 1) / total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("extra", nargs="*")
    ap.add_argument("--corne-scissors", action="store_true")
    ap.add_argument("--json")
    args = ap.parse_args()

    moves = load_moves(GEOMETRY)
    if args.corne_scissors:
        moves["row_shape"].update(ring_over_middle=1.62, ring_curl_ratio=1.0, curl_keeps_bonus=0)
    lays = layouts(args.extra)
    engine = MovementScoringEngine(lays["ЙЦУКЕН"].keys, moves).prepare_statistics(STATISTIC)

    result = {}
    for name, lay in lays.items():
        engine.update_layout(lay.keys)
        m = engine.score()
        result[name] = {"total": m.total_penalty, "home": home_share(lay),
                        "bigrams": bigram_costs(engine),
                        **{f: getattr(m, f) for f in FIELDS}}
    base = result["ЙЦУКЕН"]["total"]
    worst10 = sorted(result["ЙЦУКЕН"]["bigrams"], key=result["ЙЦУКЕН"]["bigrams"].get)[-10:]

    names = list(result)
    print(f"{'':30}" + "".join(f"{n[:12]:>13}" for n in names))
    row = lambda label, f: print(f"{label:30}" + "".join(f"{f(result[n]):13.2f}" for n in names))
    row("штраф (ЙЦУКЕН = 100)", lambda r: 100 * r["total"] / base)
    row("домашній ряд, % натискань", lambda r: r["home"])
    row("10 гірших біграм ЙЦУКЕН, %", lambda r: 100 * sum(r["bigrams"][b] for b in worst10) / base)
    print("компоненти, % штрафу ЙЦУКЕН:")
    for f in FIELDS:
        row("  " + f.replace("_penalty", ""), lambda r, f=f: 100 * r[f] / base)
    print("10 гірших біграм ЙЦУКЕН:", " ".join(reversed(worst10)))
    if args.json:
        slim = {n: {k: v for k, v in r.items() if k != "bigrams"} for n, r in result.items()}
        Path(args.json).write_text(json.dumps(slim, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
