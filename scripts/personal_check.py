"""Перевірка персонального профілю (вихід «Учня») і порівняння розкладок.

    python scripts/personal_check.py PROFILE.json [--geometry corne_42 ...] [--layout F.json ...]

1. Профіль читається й перевіряється (core/personal.py): невідома вага — помилка.
2. Для кожної клавіатури: які ваги змінились (було -> стало).
3. Розкладки (стартова режиму, ЙЦУКЕН для звичайної, --layout файли цієї геометрії)
   оцінюються за стандартними і персональними вагами: штраф і місце в рейтингу.
   Однією рукою (hand.disabled) — розкладки переносяться на шари (personal.fit_chars).
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config.main_config import GEOMETRIES, STATISTIC, geometry_config, load_moves, start_layout  # noqa: E402
from core import personal  # noqa: E402
from core.layout_factory import build_layout  # noqa: E402
from core.scorer import MovementScoringEngine  # noqa: E402

SCALE = 1e8
from config.main_config import YCUKEN_GEOMETRIES as YCUKEN  # noqa: E402


def _flat(node, prefix=""):
    if isinstance(node, dict):
        for k, v in node.items():
            yield from _flat(v, f"{prefix}{k}.")
    elif isinstance(node, (int, float)) and not isinstance(node, bool):
        yield prefix[:-1], float(node)


def weight_changes(default: dict, mine: dict) -> list[tuple[str, float, float]]:
    old = dict(_flat(default))
    return [(path, old[path], value) for path, value in _flat(mine)
            if path in old and old[path] != value]


def file_geometry(data) -> str | None:
    """Чия розкладка: геометрія з точно тими самими id позицій (id Corne — підмножина ANSI,
    тож «підмножина» не годиться)."""
    ids = {d["position_id"] for d in data}
    for name, geometry in GEOMETRIES.items():
        if ids == {p["id"] for p in geometry["positions"]}:
            return name
    return None


def candidate_layouts(geometry: str, files: list[str]) -> dict:
    out = {"стартова режиму": start_layout(geometry)}
    if geometry in YCUKEN:
        out["ЙЦУКЕН"] = build_layout(geometry_config(geometry))
    for name in files:
        data = json.loads(Path(name).read_text(encoding="utf-8"))
        if file_geometry(data) not in (geometry, geometry_config(geometry).get("same_ids_as")):
            continue      # файл іншої клавіатури
        layout = start_layout(geometry)
        chars = {d["position_id"]: d["char"] for d in data}
        for key in layout.keys:
            key.char = chars.get(key.position_id, key.char)
        out[Path(name).stem] = layout
    return out


def compare(geometry: str, profile: personal.Personal, files: list[str]) -> list[dict]:
    rows = []
    default_moves = load_moves(geometry)
    for title, layout in candidate_layouts(geometry, files).items():
        row = {"layout": title}
        for kind in ("default", "personal"):
            if kind == "personal" or not profile.hand.disabled:
                moves = personal.personal_moves(default_moves, profile, geometry) if kind == "personal" \
                    else default_moves
                keys = layout.keys
                if profile.hand.disabled:
                    derived = personal.derive_geometry(geometry_config(geometry), profile.hand, geometry,
                                                       len(personal.movable_chars(layout)))
                    keys = personal.fit_chars(build_layout(derived), layout).keys
                engine = MovementScoringEngine(keys, moves).prepare_statistics(STATISTIC)
                row[kind] = engine.score().total_penalty / SCALE
        rows.append(row)
    for kind in ("default", "personal"):
        ranked = sorted((r for r in rows if kind in r), key=lambda r: r[kind])
        for place, r in enumerate(ranked, 1):
            r[f"{kind}_place"] = place
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("profile")
    parser.add_argument("--geometry", action="append", choices=sorted(GEOMETRIES))
    parser.add_argument("--layout", action="append", default=[], help="файл розкладки (Rec>>)")
    args = parser.parse_args(argv)
    try:
        profile = personal.load_profile(args.profile)
    except (OSError, ValueError) as error:
        sys.exit(f"профіль не підходить: {error}")
    report = {}
    for geometry in args.geometry or sorted(GEOMETRIES):
        try:
            mine = personal.personal_moves(load_moves(geometry), profile, geometry)
        except ValueError as error:
            sys.exit(f"{geometry}: {error}")
        changes = weight_changes(load_moves(geometry), mine)
        rows = compare(geometry, profile, args.layout)
        report[geometry] = {"changes": changes, "layouts": rows}
        print(f"\n== {geometry}" + (f" (вимкнена рука: {profile.hand.disabled})" if profile.hand.disabled else ""))
        for path, old, new in changes:
            print(f"  {path:44} {old:7.3f} -> {new:7.3f}")
        if not changes:
            print("  ваги ті самі")
        for r in rows:
            default = f"{r['default']:8.2f} (#{r['default_place']})" if "default" in r else "        —     "
            print(f"  {r['layout']:28} стандартні {default}   персональні {r['personal']:8.2f} (#{r['personal_place']})")
    return report


if __name__ == "__main__":
    main()
