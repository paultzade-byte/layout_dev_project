"""ISO-клавіатура (generic_105_iso): та сама сітка, що ANSI, + LSGT, \\ у домашньому ряду, свої ваги клавіш."""

import random

import pytest

from config.main_config import (GEOMETRIES, GEOMETRY_TITLES, MOVES_FILES, STATISTIC, YCUKEN_GEOMETRIES,
                                geometry_config, load_moves, start_layout)
from core.layout_factory import build_layout
from core.scorer import MovementScoringEngine
from uiux.app_parts.layout_data import adapt_layout_data, layout_data_problem

ANSI, ISO = "generic_105_alpha", "generic_105_iso"


def _by_id(name):
    return {p["id"]: p for p in geometry_config(name)["positions"]}


def test_every_geometry_describes_itself():
    """Назва, файл ваг і ЙЦУКЕН — з geometry.json, без списків у коді."""
    for name, g in GEOMETRIES.items():
        assert g.get("title"), name
        assert MOVES_FILES[name] == g["moves"]
        assert GEOMETRY_TITLES[name] == g["title"]
    assert YCUKEN_GEOMETRIES == {ANSI, ISO}
    assert load_moves(ISO) == load_moves(ANSI)


def test_iso_is_ansi_plus_lsgt():
    ansi, iso = _by_id(ANSI), _by_id(ISO)
    assert set(iso) == set(ansi) | {42}
    assert iso[42]["key"] == "LSGT" and iso[42]["finger"] == "L_pinky" and iso[42]["row"] == 2
    assert iso[35]["key"] == "BKSL" and iso[35]["row"] == 1                 # \ — у домашньому ряду
    for pid, p in ansi.items():                                             # літери — ті самі клавіші ОС
        assert iso[pid].get("key") == p.get("key")
        assert iso[pid]["finger"] == p["finger"]
    letters = [p["default"] for p in iso.values() if p.get("role") != "mod"]
    assert len(letters) == len(set(letters)) == 36                          # апостроф — на LSGT
    assert "о" not in geometry_config(ISO)["altgr"]


def test_ansi_file_opens_in_iso():
    data = [{"position_id": k.position_id, "char": k.char} for k in start_layout(ANSI).keys]
    adapted = adapt_layout_data(data, geometry_config(ISO))
    assert adapted is not data and [d for d in adapted if d["position_id"] >= 42] == [{"position_id": 42, "char": "'"}]
    assert layout_data_problem(adapted, start_layout(ISO)) is None


def test_iso_key_weights():
    """base_cost: \\ дешевша, ніж на ANSI (домашній ряд), але дорожча за Є (дві колонки); LSGT — дорога."""
    efforts = {}
    for name in (ANSI, ISO):
        layout = start_layout(name)
        engine = MovementScoringEngine(layout.keys, load_moves(name))
        efforts[name] = {k.position_id: engine.position_events(engine._pos_index[k.position_id])["effort"]
                         for k in layout.keys if not k.is_frozen}
    ansi, iso = efforts[ANSI], efforts[ISO]
    assert iso[35] < ansi[35]
    assert iso[35] > iso[33]                    # \ далі за Є
    assert iso[42] > iso[11]                    # LSGT дорожча за Я
    assert {p: e for p, e in iso.items() if p not in (35, 42)} == {p: e for p, e in ansi.items() if p != 35}


def test_iso_delta_matches_full_score():
    layout = build_layout(geometry_config(ISO))
    engine = MovementScoringEngine(layout.keys, load_moves(ISO))
    engine.prepare_statistics(STATISTIC)
    engine.load(layout.keys)
    movable = [k for k in layout.keys if not k.is_frozen]
    rng = random.Random(3)
    for _ in range(5):
        a, b = rng.sample(movable, 2)
        a.char, b.char = b.char, a.char
        delta_total = engine.try_layout(layout.keys)
        engine.accept()
        full = MovementScoringEngine(layout.keys, load_moves(ISO))
        full.prepare_statistics(STATISTIC)
        assert delta_total == pytest.approx(full.score().total_penalty, rel=1e-9)


def test_trainer_translates_lsgt_on_iso():
    """Тренажер: 102-га клавіша (X11 keycode 94, Windows VK_OEM_102) друкує символ з LSGT; на ANSI — нічого."""
    from core import trainer as T
    iso = {k.position_id: k.char for k in start_layout(ISO).keys}
    on_lsgt = iso[42]
    assert on_lsgt == "'"
    x11 = T.Translator(iso, geometry_config(ISO), "x11")
    win = T.Translator(iso, geometry_config(ISO), "win32")
    assert x11.translate(94, "?", 0) == on_lsgt
    assert win.translate(0xE2, "?", 0) == on_lsgt
    assert x11.translate(51, "?", 0) == iso[35]                 # \ — у домашньому ряду, той самий BKSL
    ansi = {k.position_id: k.char for k in start_layout(ANSI).keys}
    assert T.Translator(ansi, geometry_config(ANSI), "x11").translate(94, "", 0) is None


def test_iso_has_ycuken_closeness_knob_and_preset():
    """«Близькість до ЙЦУКЕН» і «Мінімум змін від ЙЦУКЕН» — для всіх ЙЦУКЕН-геометрій, не лише ANSI."""
    from core import knobs
    for name in (ANSI, ISO):
        assert "closeness" in [k.id for k in knobs.knobs_for(name)]
        assert any(p.closeness for p in knobs.presets_for(name))
    assert "closeness" not in [k.id for k in knobs.knobs_for("corne_42")]
    assert not any(p.closeness for p in knobs.presets_for("corne_42"))


def test_ansi_file_opens_in_iso_when_lsgt_holds_a_letter():
    """Ревʼю: на дошці ISO на LSGT уже інша літера — файл ANSI однаково відкривається, апостроф іде на LSGT."""
    board = start_layout(ISO)
    keys = {k.position_id: k for k in board.keys}
    keys[42].char, keys[32].char = keys[32].char, keys[42].char        # LSGT <-> х
    data = [{"position_id": k.position_id, "char": k.char} for k in start_layout(ANSI).keys]
    adapted = adapt_layout_data(data, geometry_config(ISO))
    assert {"position_id": 42, "char": "'"} in adapted
    assert layout_data_problem(adapted, board) is None


def test_aqua_shift_comma_is_not_lsgt():
    """macOS (лише символ): «<» = Shift+кома на US — не 102-га клавіша."""
    from core import trainer as T
    iso = {k.position_id: k.char for k in start_layout(ISO).keys}
    got = T.Translator(iso, geometry_config(ISO), "aqua").translate(0, "<", T.SHIFT_MASK)
    assert got != iso[42].upper() and got != "ʼ"


def test_export_cli_ansi_file_as_iso(tmp_path):
    import json
    from core import export
    from config.paths import CONFIG_DIR
    export.main([str(CONFIG_DIR / "layout_standard_A.json"), str(tmp_path), "--geometry", ISO])
    klc = next(tmp_path.glob("*.klc")).read_text(encoding="utf-16")
    assert "OEM_102" in klc
