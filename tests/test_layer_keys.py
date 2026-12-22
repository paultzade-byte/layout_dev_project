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


def test_left_hand_third_layer_on_altgr_not_caps():
    """Лише лівою: шар 3 тримає AltGr (лівий Alt як AltGr, великий), не Caps — Caps без прошивки
    вмикав би Caps Lock. Великий тримає — мізинець на шарі 3 теж друкує."""
    d = derive(ANSI, "right")                                  # друкує ліва: 3 шари
    assert d["layers"] == 3 and d["layer_keys"] == {1: 36, 2: 43}
    by_id = {p["id"]: p for p in d["positions"]}
    assert by_id[43]["finger"] == "L_thumb" and by_id[43]["keysym"] == "Alt_L"
    assert 37 not in by_id                                     # правий AltGr лише лівою не малюється
    right = {p["id"]: p for p in derive(ANSI, "left")["positions"]}
    assert 37 in right and 43 not in right                     # лише правою — правий AltGr, лівого нема
    on2 = [p for p in d["positions"] if p.get("layer") == 2]
    assert any(p["finger"] == "L_pinky" for p in on2)
    on1 = [p for p in d["positions"] if p.get("layer") == 1]
    assert any(p["finger"] == "L_pinky" for p in on1)
    assert all(p["base"] == p["id"] % personal.LAYER_ID_STEP for p in on1 + on2)


def test_wanted_layer_key_and_fallbacks():
    d = derive(ANSI, "right", {1: 39})                         # Tab тримає шар 2, пробіл — шар 3
    assert d["layer_keys"] == {1: 39, 2: 36}
    assert derive(ANSI, "left", {1: 39})["layer_keys"] == {1: 36}   # Tab — лівої руки, її нема
    # Caps шар не тримає ніколи: старий файл з Caps — типові клавіші
    assert derive(ANSI, "right", {2: 40})["layer_keys"] == {1: 36, 2: 43}
    # старий файл з AltGr не з того боку — типовий AltGr руки, що друкує
    assert derive(ANSI, "right", {2: 37})["layer_keys"] == {1: 36, 2: 43}
    assert derive(ANSI, "left", {1: 43})["layer_keys"] == {1: 36}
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
    assert setup(ANSI, "right", {1: 39})[2]["layers"]["space_hold_layer"] == 2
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
    assert layer_hold.hold_keysyms(derive(ANSI, "right")) == {"space": 1, "Alt_L": 2, "Meta_L": 2}
    # лише лівою правого AltGr нема: старий файл з ним — шар на лівому Alt
    assert layer_hold.hold_keysyms(derive(ANSI, "right", {2: 37})) == {"space": 1, "Alt_L": 2, "Meta_L": 2}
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
        assert ui.geometry["layer_keys"] == {1: 36, 2: 43}
        letters = sorted(k.char for k in ui.layout.keys if len(k.char) == 1 and not personal.is_filler(k.char))
        space = next(s.current_key for s in ui.slots if s.id == 36)
        assert space.shown(space.layer_mark_id) == "шар 2"
        assert "пробіл" in ui._key_tip(space).lower()
        # мітку шару 2 (пробіл) — на Tab: Tab тримає шар 2, мізинець — без клавіш на шарі 2
        assert ui.set_layer_key(1, 39)
        root.update()
        assert ui.geometry["layer_keys"] == {1: 39, 2: 43}
        assert ui.moves["layers"]["space_hold_layer"] == 0
        assert not any(k.layer == 1 and k.finger.value == 1 for k in ui.layout.keys)
        assert sorted(k.char for k in ui.layout.keys
                      if len(k.char) == 1 and not personal.is_filler(k.char)) == letters
        tab = next(s.current_key for s in ui.slots if s.id == 39)
        assert tab.shown(tab.layer_mark_id) == "шар 2"
        assert not ui.set_layer_key(1, 40)                     # Caps шар не тримає
        assert ui.geometry["layer_keys"] == {1: 39, 2: 43}
        # поміняти місцями з шаром 3
        assert ui.set_layer_key(1, 43)
        root.update()
        assert ui.geometry["layer_keys"] == {1: 43, 2: 39}
        # файл пам'ятає клавіші шару; відкривається з ними після повернення до типових
        assert ui._save_to(tmp_path / "keys.json")
        data = ui.processor.layout_load(tmp_path / "keys.json")
        assert personal.layer_keys_from_data(data) == {1: 43, 2: 39}
        assert ui.set_layer_key(1, 36)
        root.update()
        ui._use_file_layer_keys(data)
        root.update()
        assert ui.geometry["layer_keys"] == {1: 43, 2: 39}
        assert ui.layout_file_problem(data) is None
        ui._apply_recorded_state(data)                          # далі «Відкрити» ставить літери з файлу
        layout, path = A.LayoutBuilderApp._session_start_layout(ANSI, "right")
        assert path is not None and layout.layer_keys == {1: 43, 2: 39}
        assert not ui._unsaved_changes()
        # тренажер: тримає шар лівий Alt (без тапу) — літера шару одразу
        tw = ui.on_train()
        root.update()
        try:
            assert tw.layer_hold.holds == {"Alt_L": 1, "Meta_L": 1, "Tab": 2}
            tw.translate = True
            typed = []
            monkeypatch.setattr(tw, "_type_char", lambda ch: typed.append(ch) or "break")
            from types import SimpleNamespace as E
            from core.trainer.translate import _ROWS
            by_id = {p["id"]: p for p in ui.geometry["positions"]}
            pid = next(k.position_id for k in ui.layout.keys
                       if k.layer == 1 and len(k.char) == 1 and not personal.is_filler(k.char))
            phys = by_id[by_id[pid]["base"]]
            # X11 — keycode, Windows — VK (тренажер читає код за tk windowingsystem)
            win = root.tk.call("tk", "windowingsystem") == "win32"
            code = _ROWS[phys["key"]][1 if win else 0]
            # поки тримають Alt, ОС ставить у state біт Alt (X11 Mod1 0x08, Windows 0x20000)
            letter = E(keysym="x", keycode=code, char="x", state=0x20000 if win else 0x08)
            tw._on_key(E(keysym="Alt_L", keycode=64, char="", state=0))
            # поки тримають Alt, клавіатура лише тренажеру: Alt+A / Alt+X не забирає віконний менеджер (XFCE)
            x11 = root.tk.call("tk", "windowingsystem") == "x11"
            assert tw.win.grab_status() == ("global" if x11 else "local")
            tw._on_key(letter)
            tw._on_key_release(letter)
            # відпускання — з іншою назвою, та сама клавіша (Corne: Alt_L натиснули, Meta_L відпустили)
            tw._on_key_release(E(keysym="Meta_L", keycode=64, char="", state=0x02))
            tw._on_key(letter)                                  # шар відпущено (після паузи)
            assert tw.win.grab_status() == "local"              # Alt відпущено — скорочення системи діють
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


@needs_display
def test_gui_one_hand_shows_only_own_altgr(tmp_path, monkeypatch):
    """Однією рукою на дошці лише AltGr руки, що друкує (лише лівою — лівий Alt як AltGr, лише
    правою — правий AltGr); вибору сторони в «Руки ▾» нема. Caps мітку шару не приймає."""
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    from uiux import app as A
    from uiux import render
    popups = []
    monkeypatch.setattr(A.tk.Menu, "tk_popup", lambda self, *a, **k: popups.append(self))
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves(ANSI), geometry_name=ANSI,
                                on_layout_changed=A.make_score_display(A.STATISTIC, A.MOVES_CONFIG))
        root.update()
        ids = lambda: {s.id for s in ui.slots}
        assert 37 in ids() and 43 not in ids()                  # обома руками — звичайна дошка
        assert ui.set_hand("right")                             # друкує ліва
        root.update()
        assert ui.geometry["layer_keys"] == {1: 36, 2: 43}
        assert 43 in ids() and 37 not in ids()
        assert ui.geometry["altgr"] == {}                       # AltGr тримає шар: позначок AltGr нема
        on3 = {k.char for k in ui.layout.keys if k.layer == 2}
        assert {"'", "ї", "ґ"} <= on3                           # що було на AltGr — на шарі AltGr
        assert not ui._unsaved_changes()                         # щойно увімкнений режим — без «збережи?»
        caps = next(s.current_key for s in ui.slots if s.id == 40)
        assert not caps.can_hold                                # тягнути мітку шару на Caps не можна
        captions = [t for t, _, _ in render.layer_captions(ui.geometry, ANSI)]
        assert captions == ["шар 2 · утримуй пробіл", "шар 3 · утримуй AltGr зліва"]
        ui.show_hands_menu()
        menu = popups[-1]
        assert not any("AltGr" in str(menu.entrycget(i, "label"))
                       for i in range(menu.index("end") + 1) if menu.type(i) == "radiobutton")
        assert ui.set_hand("left")                              # друкує права
        root.update()
        assert 37 in ids() and 43 not in ids()
    finally:
        root.destroy()
