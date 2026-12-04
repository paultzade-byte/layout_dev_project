"""Розкладки Corne і «Звичайної» (ANSI), перенесені на Dactyl: файли для «Відкрити…» в режимі
Dactyl + картинки. Для людини з Dactyl (класична, 34 клавіші на половину).

    .venv/bin/python scripts/dactyl_variants.py --corne CORNE.json --ansi ANSI.json --out ТЕКА

Corne -> Dactyl: ті самі id літер (geometry `same_ids_as`), великі пальці Corne відкидаються.
ANSI -> Dactyl: за фізичною клавішею (xkb `key` у generic_105_alpha), як на Ergodox-подібній
Dactyl: Q..T / Y..P, A..G / H..; , Z..B / N../ — ті самі ряди й пальці; клавіші праворуч від
літер (AD11, AC11, AD12, BKSL) — у праву зовнішню колонку (мізинець). Набір символів — як у Corne:
крапка ANSI (AC11) стає апострофом (на ANSI він на AltGr+о), ґ (TLDE) — AltGr+г, як усюди на Dactyl.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config.main_config import geometry_config, start_layout  # noqa: E402
from core.layout_factory import build_layout  # noqa: E402
from uiux import render  # noqa: E402
from uiux.app import adapt_layout_data, layout_data_problem  # noqa: E402

DACTYL = "dactyl"
# ANSI xkb-клавіша -> (рука, ряд, колонка) на Dactyl (колонки — як у geometry.json)
ROWS = {"AD": 0, "AC": 1, "AB": 2}
ANSI_TO_DACTYL = {f"{r}{i:02d}": ("L", row, i) if i <= 5 else ("R", row, i - 5)
                  for r, row in ROWS.items() for i in range(1, 11)}
ANSI_TO_DACTYL.update({"AD11": ("R", 0, 6), "AC11": ("R", 1, 6), "AD12": ("R", 2, 6), "BKSL": ("R", -1, 6)})
ANSI_REPLACE = {".": "'"}      # крапка -> апостроф (набір символів Dactyl = Corne)
ANSI_DROP = {"ґ"}              # ґ — AltGr+г


def _by_cell(geometry):
    return {(p["hand"], p["row"], p["col"]): p["id"] for p in geometry["positions"] if p.get("role") != "mod"}


def from_corne(data: list[dict]) -> dict[int, str]:
    return {d["position_id"]: d["char"] for d in adapt_layout_data(data, geometry_config(DACTYL))}


def from_ansi(data: list[dict]) -> dict[int, str]:
    ansi = {p["id"]: p.get("key") for p in geometry_config("generic_105_alpha")["positions"]}
    cells = _by_cell(geometry_config(DACTYL))
    out = {}
    for d in data:
        key, ch = ansi.get(d["position_id"]), d["char"]
        if not key or not ch or ch in ANSI_DROP:
            continue
        if key not in ANSI_TO_DACTYL:
            raise ValueError(f"клавіша {key} ({ch!r}) не має місця на Dactyl")
        out[cells[ANSI_TO_DACTYL[key]]] = ANSI_REPLACE.get(ch, ch)
    return out


def dactyl_file(chars: dict[int, str]) -> list[dict]:
    """Повний файл режиму Dactyl: літери з chars, решта слотів порожні, великі пальці — як є."""
    layout = build_layout(geometry_config(DACTYL))
    data = []
    for key in layout.keys:
        char = chars.get(key.position_id, "" if key.char and len(key.char) == 1 else key.char)
        data.append({"position_id": key.position_id, "char": char, "is_frozen": not char or len(char) > 1})
    problem = layout_data_problem(data, start_layout(DACTYL))
    if problem:
        raise ValueError(problem)
    return data


def write(data, out: Path, name: str, title: str):
    path = out / f"layout_dactyl_{name}.json"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    layout = build_layout(geometry_config(DACTYL))
    by_id = {d["position_id"]: d["char"] for d in data}
    for key in layout.keys:
        key.char = by_id[key.position_id]
    png = render.save(layout.keys, geometry_config(DACTYL), DACTYL, out / f"layout_dactyl_{name}.png", title)
    print(path, png, sep="\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--corne", type=Path, help="файл розкладки Corne (Зберегти в режимі Corne)")
    ap.add_argument("--ansi", type=Path, help="файл розкладки «Звичайної» (ANSI)")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    load = lambda p: json.loads(p.read_text(encoding="utf-8"))
    if args.corne:
        write(dactyl_file(from_corne(load(args.corne))), args.out, "corne", "Dactyl · розкладка з Corne")
    if args.ansi:
        write(dactyl_file(from_ansi(load(args.ansi))), args.out, "ansi", "Dactyl · розкладка зі Звичайної (ANSI)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
