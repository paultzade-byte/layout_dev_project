"""Dactyl: файли Corne відкриваються в режимі Dactyl, ANSI переноситься за фізичними клавішами."""
import json
import sys
from pathlib import Path

from config.main_config import CONFIG_DIR, geometry_config, start_layout
from uiux.app import adapt_layout_data, layout_data_problem

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import dactyl_variants as V  # noqa: E402


def _file(layout):
    return [{"position_id": k.position_id, "char": k.char, "is_frozen": k.is_frozen} for k in layout.keys]


def test_corne_file_opens_in_dactyl():
    data = _file(start_layout("corne_42"))
    dactyl = start_layout("dactyl")
    assert layout_data_problem(data, dactyl) is not None            # як є — інша клавіатура
    adapted = adapt_layout_data(data, geometry_config("dactyl"))
    assert layout_data_problem(adapted, dactyl) is None
    assert not any(len(d["char"]) > 1 for d in adapted)              # великі пальці Corne відкинуті
    assert adapt_layout_data(data, geometry_config("corne_42")) is data


def test_ansi_to_dactyl_same_letters_rows_fingers():
    ansi = json.loads((CONFIG_DIR / "layout_standard_A.json").read_text(encoding="utf-8"))
    data = V.dactyl_file(V.from_ansi(ansi))                          # перевірка набору — всередині
    std = {p["id"]: p for p in geometry_config("generic_105_alpha")["positions"]}
    dac = {p["id"]: p for p in geometry_config("dactyl")["positions"]}
    where = {d["char"]: dac[d["position_id"]] for d in data if len(d["char"]) == 1}
    for d in ansi:
        p, ch = std[d["position_id"]], d["char"]
        if p.get("key", "")[:2] in V.ROWS and int(p["key"][2:]) <= 10:
            q = where[V.ANSI_REPLACE.get(ch, ch)]
            assert (q["row"], q["finger"]) == (p["row"], p["finger"]), ch
    assert "ґ" not in where and "." not in where and "'" in where


def test_corne_variant_matches_corne_letters():
    corne = _file(start_layout("corne_42"))
    data = {d["position_id"]: d["char"] for d in V.dactyl_file(V.from_corne(corne))}
    for d in corne:
        if len(d["char"]) <= 1 and d["char"]:
            assert data[d["position_id"]] == d["char"]


def test_trainer_fingers_skip_empty_slots():
    """Порожні слоти Dactyl (ряд цифр, нижній ряд) не стають «літерою» '' у key_fingers."""
    from core import trainer as T
    chars = {k.position_id: k.char for k in start_layout("dactyl").keys}
    fingers = T.key_fingers(chars, geometry_config("dactyl"))
    assert "" not in fingers and "ґ" in fingers and len(fingers) == 35
