"""Оціночник розкладок з полярним графіком: сильні та слабкі сторони (core/evaluator.py).

    python scripts/layout_polar.py [--geometry NAME] [--html OUT.html] [--json OUT.json] [Назва=]ФАЙЛ ...

ФАЙЛ — розкладка програми (JSON), {id клавіші: літера} (JSON; id + 1000 — на AltGr), розкладка Monkeytype (JSON з "keys", лише ANSI) або '-' — типова
розкладка клавіатури (для звичайної це ЙЦУКЕН). Перша розкладка — база: на графіку вона сіра.
--rescale — порахувати шкалу заново (хвилини; інакше береться config/evaluator_scale.json).
Без --html / --json — таблиця в термінал. Під квотою CPU (CLAUDE.md).
"""

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config.main_config import GEOMETRIES, STATISTIC, YCUKEN_GEOMETRIES, geometry_config  # noqa: E402
from core.evaluator import (AXES, EvaluatorError, LayoutEvaluator, geometry_id, load_scale,  # noqa: E402
                            save_scale, statistic_id)
from core.layout_factory import build_layout  # noqa: E402

TEMPLATE = Path(__file__).with_name("layout_polar.html")
MARKER = "/*DATA*/null"
ALTGR_ID = 1000      # {id: літера}: id клавіші + 1000 — та сама клавіша з AltGr
# рядки Monkeytype ansi -> ряди клавіатури; з цифрового ряду — лише клавіша `
MONKEYTYPE_ROWS = {"row1": -1, "row2": 0, "row3": 1, "row4": 2}


def letter_slots(geometry: dict) -> list[int]:
    return [p["id"] for p in geometry["positions"] if p.get("role") != "mod" and p.get("default")]


def monkeytype_chars(data: dict, geometry: dict) -> tuple[dict, dict]:
    if data.get("type") != "ansi" or "x" not in geometry["positions"][0]:
        raise EvaluatorError("розкладку Monkeytype можна оцінити лише як ANSI на звичайній клавіатурі")
    slots = set(letter_slots(geometry))
    chars, altgr = {}, {}
    for name, row in MONKEYTYPE_ROWS.items():
        ids = [p["id"] for p in sorted(geometry["positions"], key=lambda p: p["x"])
               if p["row"] == row and p["id"] in slots]
        for pid, key in zip(ids, data["keys"][name]):
            chars[pid] = key[0]
            if len(key) > 2:
                altgr[pid] = key[2]
    return chars, altgr


def load_chars(path: str, geometry: dict) -> tuple[dict[int, str], dict[int, str]]:
    """-> ({клавіша: літера}, {клавіша: літера на AltGr})."""
    if path == "-":
        return {p["id"]: p.get("default", "") for p in geometry["positions"]}, {}
    data = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
    if isinstance(data, dict) and "keys" in data:
        return monkeytype_chars(data, geometry)
    if isinstance(data, dict) and data and all(k.isdigit() and isinstance(v, str) for k, v in data.items()):
        ids = {int(k): v for k, v in data.items()}
        return ({i: c for i, c in ids.items() if i < ALTGR_ID},
                {i - ALTGR_ID: c for i, c in ids.items() if i >= ALTGR_ID})
    if not isinstance(data, list):
        raise EvaluatorError("невідомий формат файлу")
    if any(d.get("layer") for d in data):
        raise EvaluatorError("розкладка з шарами (однією рукою) не оцінюється")
    unknown = {d["position_id"] for d in data} - {p["id"] for p in geometry["positions"]}
    if unknown:
        raise EvaluatorError(f"файл іншої клавіатури (позиції {sorted(unknown)[:5]})")
    return ({d["position_id"]: d["char"] for d in data},
            {d["position_id"]: d["altgr"] for d in data if isinstance(d.get("altgr"), str)})


def split_name(arg: str, geometry_name: str) -> tuple[str, str]:
    name, sep, path = arg.partition("=")
    if sep and name and not Path(arg).exists():
        return name, path
    if arg == "-":
        return ("ЙЦУКЕН" if geometry_name in YCUKEN_GEOMETRIES else "Типова"), arg
    return Path(arg).stem, arg


def evaluate_files(args_layouts: list[str], geometry_name: str, rescale: bool = False) -> dict:
    geometry = geometry_config(geometry_name)
    evaluator = LayoutEvaluator(build_layout(geometry).keys, STATISTIC)
    slots = letter_slots(geometry)
    stat, geo = statistic_id(STATISTIC), geometry_id(evaluator, slots)
    scale = None if rescale else load_scale(geometry_name, stat, geo)
    if scale is None:
        print("рахую шкалу…", file=sys.stderr)
        scale = evaluator.make_scale(slots)
        save_scale(geometry_name, stat, geo, scale)
    positions = {p["id"]: p for p in geometry["positions"]}
    layouts = []
    for arg in args_layouts:
        name, path = split_name(arg, geometry_name)
        try:
            chars, altgr = load_chars(path, geometry)
            result = evaluator.evaluate(chars, scale, name, altgr)
        except EvaluatorError as error:
            raise EvaluatorError(f"{name}: {error}") from error
        result["keys"] = [{"char": ch, "row": positions[i]["row"], "x": positions[i].get("x", positions[i]["col"]),
                           "hand": positions[i]["hand"], "finger": positions[i]["finger"],
                           "altgr": altgr.get(i, "") if altgr.get(i) in result["altgr"] else ""}
                          for i, ch in chars.items() if len(ch) == 1 and i in positions]
        layouts.append(result)
    return {"geometry": geometry_name, "geometry_title": geometry.get("title", geometry_name),
            "axes": [asdict(a) for a in AXES], "scale": scale, "layouts": layouts}


def html(report: dict) -> str:
    template = TEMPLATE.read_text(encoding="utf-8")
    assert template.count(MARKER) == 1
    # «<» у назвах не має закрити <script>
    return template.replace(MARKER, json.dumps(report, ensure_ascii=False).replace("<", "\\u003c"))


def print_table(report: dict) -> None:
    layouts = report["layouts"]
    width = max(15, *(len(l["name"]) for l in layouts)) + 2
    print(f"{report['geometry_title']}: бал 0–100 (виміряне значення)")
    print(" " * 26 + "".join(f"{l['name']:>{width}}" for l in layouts))
    for a in report["axes"]:
        cells = (l["axes"][a["id"]] for l in layouts)
        print(f"{a['title']:<26}" + "".join(f"{int(c['score'] + 0.5)} ({c['value']:.2f})".rjust(width) for c in cells))
    titles = {a["id"]: a["title"] for a in report["axes"]}
    for l in layouts:
        lost = f"; нема літер: {' '.join(l['missing'])}" if l["missing"] else ""
        if l["altgr"]:
            lost += f"; на AltGr {' '.join(l['altgr'])} — {l['altgr_share']:.1f}% (осі цієї ціни не бачать)"
        print(f"\n{l['name']} — враховано {l['coverage']:.1f}% натискань{lost}")
        print("  сильне: " + (", ".join(titles[i] for i in l["strong"]) or "—"))
        print("  слабке: " + (", ".join(titles[i] for i in l["weak"]) or "—"))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("layouts", nargs="+", metavar="[Назва=]ФАЙЛ")
    parser.add_argument("--geometry", choices=sorted(GEOMETRIES), default="generic_105_alpha")
    parser.add_argument("--html", type=Path)
    parser.add_argument("--json", type=Path)
    parser.add_argument("--rescale", action="store_true")
    args = parser.parse_args(argv)
    try:
        report = evaluate_files(args.layouts, args.geometry, args.rescale)
    except (EvaluatorError, OSError, ValueError) as error:
        print(f"помилка: {error}", file=sys.stderr)
        return 1
    if args.json:
        args.json.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    if args.html:
        args.html.write_text(html(report), encoding="utf-8")
    if not (args.json or args.html):
        print_table(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
