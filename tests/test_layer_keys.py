"""Клавіша шару однією рукою: де вона (типова / перетягнута / з файлу), зайнятий палець,
межі слів у скорері, утримання в тренажері (тап пробілу), перекладачі на шарах."""
import os

import pytest

from config.main_config import STATISTIC, geometry_config, load_moves, start_layout
from core import personal
from core.layout_factory import build_layout
from core.scorer import MovementScoringEngine
from core.trainer import layer_hold
from core.trainer.layer_hold import LayerHold
from core.trainer.translate import CharTranslator, Translator

ANSI, CORNE = "generic_105_alpha", "corne_42"


def derive(geo, off, wanted=None):
    source = start_layout(geo)
    return personal.derive_geometry(geometry_config(geo), personal.HandProfile(disabled=off), geo,
                                    len(personal.movable_chars(source)), wanted)


def setup(geo, off, wanted=None):
    d = derive(geo, off, wanted)
    layout = personal.fit_chars(build_layout(d), start_layout(geo))
    prof = personal.Personal(hand=personal.HandProfile(disabled=off))
    moves = personal.layer_moves(personal.personal_moves(load_moves(geo), prof, geo), d)
    return d, layout, moves


# ---------------------------------------------------------------- геометрія

def test_ansi_space_holds_layer_for_either_hand():
    for off, active in (("left", "R"), ("right", "L")):
        d = derive(ANSI, off)
        by_id = {p["id"]: p for p in d["positions"]}
        assert d["layer_keys"][1] == 36                       # пробіл — під обома великими
        assert by_id[36]["hand"] == active and by_id[36]["finger"] == f"{active}_thumb"
        assert by_id[36]["layer_key"] == 1


def test_pinky_holding_layer_has_no_keys_on_it():
    d = derive(ANSI, "right")                                  # друкує ліва: 3 шари
    assert d["layers"] == 3 and d["layer_keys"] == {1: 36, 2: 40}      # шар 3 — Caps (мізинець)
    on2 = [p for p in d["positions"] if p.get("layer") == 2]
    assert on2 and all(p["finger"] != "L_pinky" for p in on2)
    on1 = [p for p in d["positions"] if p.get("layer") == 1]
    assert any(p["finger"] == "L_pinky" for p in on1)          # великий тримає — мізинець вільний
    assert all(p["base"] == p["id"] % personal.LAYER_ID_STEP for p in on1 + on2)


def test_wanted_layer_key_and_fallbacks():
    d = derive(ANSI, "right", {1: 40})                         # Caps тримає шар 2, пробіл — шар 3
    assert d["layer_keys"] == {1: 40, 2: 36}
    assert derive(ANSI, "left", {1: 40})["layer_keys"] == {1: 36}   # Caps — лівої руки, її нема
    assert derive(CORNE, "right", {"1": 34})["layer_keys"] == {1: 34}
    assert derive(CORNE, "right")["layer_keys"] == {1: 33}     # ⌫ / Alt під лівим великим
    assert derive(CORNE, "left")["layer_keys"] == {1: 37}


def test_layer_keys_from_file_data():
    data = [{"position_id": 36, "char": "SPA", "layer_key": 1}, {"position_id": 40, "char": "Caps",
                                                                 "layer_key": 2},
            {"position_id": 1, "char": "а", "layer_key": True}, "сміття", {"layer_key": 1}]
    assert personal.layer_keys_from_data(data) == {1: 36, 2: 40}
    assert personal.layer_keys_from_data(None) == {}


def test_layer_moves_marks_space_layer_only():
    assert setup(ANSI, "left")[2]["layers"]["space_hold_layer"] == 1
    assert setup(ANSI, "right", {1: 40})[2]["layers"]["space_hold_layer"] == 2
    assert setup(CORNE, "right")[2]["layers"]["space_hold_layer"] == 0
    moves = load_moves(CORNE)
    assert personal.layer_moves(moves, geometry_config(CORNE)) is moves   # без шарів — без змін


def test_fit_keeps_frozen_letters():
    d = derive(CORNE, "left")
    source = start_layout(CORNE)
    kept = next(k for k in source.keys if k.char == "о")
    kept.is_frozen = True
    layout = personal.fit_chars(build_layout(d), source)
    assert sum(1 for k in layout.keys if k.char == "о") == 1


# ---------------------------------------------------------------- скорер

def test_word_edges_count_as_layer_switches():
    d, layout, moves = setup(ANSI, "left")
    engine = MovementScoringEngine(layout.keys, moves)
    engine.prepare_statistics(STATISTIC)
    with_edges = engine.score()
    assert engine._layer_edge() > 0
    no_space = dict(moves, layers=dict(moves["layers"], space_hold_layer=0.0))
    plain = MovementScoringEngine(layout.keys, no_space)
    plain.prepare_statistics(STATISTIC)
    assert plain._layer_edge() < engine._layer_edge()          # пробіл тримає шар — дорожче
    assert with_edges.layer_penalty > plain.score().layer_penalty
    per_char = engine.per_char_penalty()
    total = with_edges.total_penalty - engine._hand_run_constant()
    assert sum(per_char.values()) == pytest.approx(total, rel=1e-9)


def test_delta_matches_full_score_with_edges():
    import random
    d, layout, moves = setup(ANSI, "right")
    engine = MovementScoringEngine(layout.keys, moves)
    engine.prepare_statistics(STATISTIC)
    engine.load(layout.keys)
    movable = [k for k in layout.keys if len(k.char) == 1 and not k.is_frozen]
    rng = random.Random(3)
    for _ in range(60):
        a, b = rng.sample(movable, 2)
        a.char, b.char = b.char, a.char
        fast = engine.try_layout(layout.keys)
        engine.update_layout(layout.keys)
        assert fast == pytest.approx(engine.score().total_penalty, rel=1e-9)
        engine.try_layout(layout.keys)
        engine.accept()


# ---------------------------------------------------------------- тренажер: утримання

def test_space_tap_types_space():
    h = LayerHold({"space": 1})
    assert h.press("space", 65, None) == []
    assert h.press("space", 65, None) == []                    # автоповтор
    assert h.release("space", 65) == [("tap", " ")]


def test_space_hold_letter_released_first_is_layer():
    h = LayerHold({"space": 1})
    h.press("space", 65, None)
    assert h.press("a", 38, "A") == []                          # чекає рішення
    assert h.release("a", 38) == [("key", "A", 1)]
    assert h.press("s", 39, "S") == [("key", "S", 1)]           # вирішено — одразу шар
    assert h.release("space", 65) == []                         # утримання — без пробілу


def test_space_released_first_is_tap_then_base_letter():
    h = LayerHold({"space": 1})
    h.press("space", 65, None)
    h.press("a", 38, "A")                                       # швидкий друк: літера до відпускання
    assert h.release("space", 65) == [("tap", " "), ("key", "A", 0)]
    assert h.layer == 0 and h.press("a", 38, "A") == [("key", "A", 0)]


def test_hold_without_tap_is_layer_at_once():
    h = LayerHold({"Caps_Lock": 2, "space": 1})
    h.press("Caps_Lock", 66, None)
    assert h.press("a", 38, "A") == [("key", "A", 2)]
    assert h.release("Caps_Lock", 66) == []


def test_hold_keysyms_from_geometry():
    assert layer_hold.hold_keysyms(derive(ANSI, "right")) == {"space": 1, "Caps_Lock": 2}
    # Alt з Shift X11 називає Meta_L — та сама клавіша; 33 (⌫) шле лише Alt
    assert layer_hold.hold_keysyms(derive(CORNE, "right")) == {"Alt_L": 1, "Meta_L": 1}
    assert layer_hold.shift_layers(derive(CORNE, "right")) == set()
    assert layer_hold.shift_layers(derive(CORNE, "left")) == {1}   # 37: Alt+RShift
    d = derive(CORNE, "left", {1: 36})                          # пробіл Corne тримає DIGITS прошивки
    assert layer_hold.hold_keysyms(d) == {} and layer_hold.unseen_layers(d) == [1]


# ---------------------------------------------------------------- перекладачі

def test_translator_types_layer_letters_by_physical_key():
    d, layout, _ = setup(ANSI, "left")                          # друкує права
    chars = {k.position_id: k.char for k in layout.keys if k.char and not personal.is_filler(k.char)}
    tr = Translator(chars, d, "x11")
    by_id = {p["id"]: p for p in d["positions"]}
    pid = next(p for p, ch in chars.items() if p >= personal.LAYER_ID_STEP and len(ch) == 1)
    key = by_id[by_id[pid]["base"]]["key"]
    from core.trainer.translate import _ROWS
    keycode = _ROWS[key][0]
    assert tr.translate(keycode, "", 0, layer=1) == chars[pid]
    base = chars.get(by_id[pid]["base"])
    assert tr.translate(keycode, "", 0) == base


def test_char_translator_layers_on_corne():
    d, layout, _ = setup(CORNE, "left")
    chars = {k.position_id: k.char for k in layout.keys if k.char and not personal.is_filler(k.char)}
    installed = {k.position_id: k.char for k in start_layout(CORNE).keys if len(k.char) == 1}
    tr = CharTranslator(installed, chars, d)
    pid = next(p for p, ch in chars.items() if p >= personal.LAYER_ID_STEP and len(ch) == 1)
    sent = installed[pid % personal.LAYER_ID_STEP]
    assert tr.translate(sent, layer=1) == chars[pid]
    assert tr.translate(sent.upper(), layer=1) == chars[pid].upper()


# ---------------------------------------------------------------- вигляд (дошка, картинка)

def test_dactyl_layer_keys_are_thumbs_space_for_right():
    assert derive("dactyl", "left")["layer_keys"] == {1: 64}     # друкує права: пробіл (тап — пробіл)
    assert derive("dactyl", "right")["layer_keys"] == {1: 57}    # друкує ліва: Alt (пробілу нема)
    by_id = {p["id"]: p for p in derive("dactyl", "left")["positions"]}
    assert by_id[64]["types_space"] and by_id[64]["keysym"] == "space"


def test_dactyl_one_hand_letters_only_in_letter_block_like_corne():
    # ряд цифр (-1) і нижній ряд (3) на двох руках порожні — однією рукою їх нема, літери — у 3x6
    for off in ("left", "right"):
        d, layout, _ = setup("dactyl", off)
        letters = [p for p in d["positions"] if personal.is_letter_slot(p)]
        assert {p["row"] for p in letters} == {0, 1, 2}
        assert d["layers"] == 2 and len(letters) == 36             # 18 на шар, як і Corne
        chars = [k.char for k in layout.keys if len(k.char) == 1 and not personal.is_filler(k.char)]
        assert sorted(chars) == sorted(personal.movable_chars(start_layout("dactyl")))


def test_layer_panels_separate_layers_with_captions():
    from uiux import render
    assert render.layer_panels(geometry_config("dactyl"), "dactyl") == []       # обидві руки — без підкладок
    for geo, off in (("dactyl", "left"), ("dactyl", "right"), (CORNE, "left"), (ANSI, "right")):
        d = derive(geo, off)
        panels = render.layer_panels(d, geo)
        assert [p["layer"] for p in panels] == list(range(d["layers"]))
        assert panels[0]["text"] == "шар 1 · основний"
        assert all(p["x0"] >= 0 and p["y0"] >= render.LAYER_CAPTION_H for p in panels)
        # кожна клавіша — всередині підкладки свого шару; підкладки не перекриваються
        for pos, x, y, w in render.key_cells(d, geo):
            box = panels[pos.get("layer", 0)]
            assert box["x0"] < x and x + w < box["x1"] and box["y0"] < y < box["y1"], (geo, off, pos["id"])
        boxes = sorted((p["x0"], p["x1"]) for p in panels)
        gaps = [b[0] - a[1] for a, b in zip(boxes, boxes[1:])]
        assert gaps == [render.LAYER_GAP - 2 * render.LAYER_PAD] * len(gaps), (geo, off, gaps)
    # основний шар — на боці своєї руки: права рука — шари ліворуч
    panels = render.layer_panels(derive("dactyl", "left"), "dactyl")
    assert panels[1]["x1"] < panels[0]["x0"]
    # схема тренажера — без місця під підкладки
    d = derive("dactyl", "left")
    assert min(y for _, _, y, _ in render.key_cells(d, "dactyl", panels=False)) == 0


def test_layer_caption_names_what_the_key_sends_when_held():
    from uiux import render
    caption = lambda geo, off: render.layer_panels(derive(geo, off), geo)[1]["text"]   # noqa: E731
    assert caption(CORNE, "right") == "шар 2 · утримуй Alt"            # 33: тап ⌫, утримання Alt
    assert caption(CORNE, "left") == "шар 2 · утримуй Alt+Shift"       # 37: Alt+RShift
    assert caption(ANSI, "left") == "шар 2 · утримуй пробіл"
    assert caption("dactyl", "left") == "шар 2 · утримуй пробіл"


def test_png_and_svg_draw_layer_panels(tmp_path):
    from uiux import render
    d, layout, _ = setup("dactyl", "right")
    svg = render.render_svg(layout.keys, d, "dactyl")
    assert "шар 1 · основний" in svg and "шар 2 · утримуй Alt" in svg
    assert render.render_png(layout.keys, d, "dactyl", tmp_path / "d.png", scale=1).stat().st_size > 0


# ---------------------------------------------------------------- GUI

tk = pytest.importorskip("tkinter")
needs_display = pytest.mark.skipif(not os.environ.get("DISPLAY") and os.name != "nt",
                                   reason="немає дисплея (xvfb-run)")


@needs_display
def test_gui_drag_layer_key_save_and_reopen(tmp_path, monkeypatch):
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves(ANSI), geometry_name=ANSI,
                                on_layout_changed=A.make_score_display(A.STATISTIC, A.MOVES_CONFIG))
        root.update()
        assert ui.set_hand("right")                             # друкує ліва
        root.update()
        assert ui.geometry["layer_keys"] == {1: 36, 2: 40}
        letters = sorted(k.char for k in ui.layout.keys if len(k.char) == 1 and not personal.is_filler(k.char))
        space = next(s.current_key for s in ui.slots if s.id == 36)
        assert space.shown(space.layer_mark_id) == "шар 2"
        assert "пробіл" in ui._key_tip(space).lower()
        # мітку шару 2 (пробіл) — на Tab: Tab тримає шар 2, мізинець — без клавіш на шарі 2
        assert ui.set_layer_key(1, 39)
        root.update()
        assert ui.geometry["layer_keys"] == {1: 39, 2: 40}
        assert ui.moves["layers"]["space_hold_layer"] == 0
        assert not any(k.layer == 1 and k.finger.value == 1 for k in ui.layout.keys)
        assert sorted(k.char for k in ui.layout.keys
                      if len(k.char) == 1 and not personal.is_filler(k.char)) == letters
        tab = next(s.current_key for s in ui.slots if s.id == 39)
        assert tab.shown(tab.layer_mark_id) == "шар 2"
        # поміняти місцями з шаром 3
        assert ui.set_layer_key(1, 40)
        root.update()
        assert ui.geometry["layer_keys"] == {1: 40, 2: 39}
        # файл пам'ятає клавіші шару; відкривається з ними після повернення до типових
        assert ui._save_to(tmp_path / "keys.json")
        data = ui.processor.layout_load(tmp_path / "keys.json")
        assert personal.layer_keys_from_data(data) == {1: 40, 2: 39}
        assert ui.set_layer_key(1, 36)
        root.update()
        ui._use_file_layer_keys(data)
        root.update()
        assert ui.geometry["layer_keys"] == {1: 40, 2: 39}
        assert ui.layout_file_problem(data) is None
        layout, path = A.LayoutBuilderApp._session_start_layout(ANSI, "right")
        assert path is not None and layout.layer_keys == {1: 40, 2: 39}
        assert not ui._unsaved_changes()
        # тренажер: тримає шар Caps (без тапу) — літера шару одразу
        tw = ui.on_train()
        root.update()
        try:
            assert tw.layer_hold.holds == {"Caps_Lock": 1, "Tab": 2}
            tw.translate = True
            typed = []
            monkeypatch.setattr(tw, "_type_char", lambda ch: typed.append(ch) or "break")
            from types import SimpleNamespace as E
            from core.trainer.translate import _ROWS
            by_id = {p["id"]: p for p in ui.geometry["positions"]}
            pid = next(k.position_id for k in ui.layout.keys
                       if k.layer == 1 and len(k.char) == 1 and not personal.is_filler(k.char))
            phys = by_id[by_id[pid]["base"]]
            code = _ROWS[phys["key"]][0]
            letter = E(keysym="x", keycode=code, char="x", state=0)
            tw._on_key(E(keysym="Caps_Lock", keycode=66, char="", state=0))
            tw._on_key(letter)
            tw._on_key_release(letter)
            # відпускання — з іншою назвою, та сама клавіша (Corne: Alt_L натиснули, Meta_L відпустили)
            tw._on_key_release(E(keysym="Meta_L", keycode=66, char="", state=0x02))
            tw._on_key(letter)                                  # шар відпущено (після паузи)
            root.after(60)
            root.update()
            base = ui.keys_by_position[phys["id"]].char
            assert typed[0] == ui.keys_by_position[pid].char.lower()
            assert typed[-1] == base.lower()
        finally:
            tw.close()
    finally:
        root.destroy()


def test_gui_corne_hold_shift_key_and_user_shift(tmp_path, monkeypatch):
    """Corne 37 шле Alt+RShift одним звітом (у будь-якому порядку; Alt з Shift X11 зве Meta_L):
    її Shift — не регістр; Shift людини разом з нею — велика літера шару."""
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    from types import SimpleNamespace as E
    from uiux import app as A
    from uiux.trainer_parts import typing_input
    clock = [100.0]
    monkeypatch.setattr(typing_input.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(typing_input.trainer, "fit", lambda ch, caps: ch)   # регістр як є («Великі»)
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves(CORNE), geometry_name=CORNE,
                                on_layout_changed=A.make_score_display(A.STATISTIC, A.MOVES_CONFIG))
        root.update()
        assert ui.set_hand("left")                              # друкує права, шар тримає 37
        root.update()
        tw = ui.on_train()
        root.update()
        try:
            by_id = {p["id"]: p for p in tw.geometry["positions"]}
            pid, layer_ch = next((by_id[k]["base"], c) for k, c in tw.chars.items()
                                 if by_id.get(k, {}).get("layer") == 1 and c.isalpha())
            base_ch = tw.chars[pid]
            installed = {p: c for p, c in tw.chars.items() if not by_id.get(p, {}).get("layer")}
            tw.corne, tw.translate = True, True
            tw.corne_tr = CharTranslator(installed, tw.chars, tw.geometry)
            assert tw.shift_layers == {1}
            typed = []
            monkeypatch.setattr(tw, "_type_char", lambda ch: typed.append(ch) or "break")

            def play(steps):
                typed.clear()
                for dt, kind, keysym, code, ch in steps:
                    clock[0] += dt
                    (tw._on_key if kind == "D" else tw._on_key_release)(E(keysym=keysym, keycode=code, char=ch, state=0))
                root.after(60)
                root.update()
                return [c for c in typed if c]

            up, low = base_ch.upper(), base_ch
            hold = [(0, "D", "Shift_R", 62, ""), (0.001, "D", "Meta_L", 64, "")]
            free = [(0.3, "U", "Meta_L", 64, ""), (0, "U", "Shift_R", 62, "")]
            assert play(hold + [(0.1, "D", "x", 33, up), (0.03, "U", "x", 33, "")] + free) == [layer_ch]
            assert play([(0, "D", low, 33, low), (0.03, "U", "x", 33, "")]) == [base_ch]
            mine = [(0, "D", "Shift_L", 50, ""), (0.15, "D", "Alt_L", 64, ""), (0, "D", "Shift_R", 62, "")]
            assert play(mine + [(0.03, "D", "x", 33, up), (0.03, "U", "x", 33, "")] + free
                        + [(0.05, "U", "Shift_L", 50, "")]) == [layer_ch.upper()]
        finally:
            tw.close()
    finally:
        root.destroy()
