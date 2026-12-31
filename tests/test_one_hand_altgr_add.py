"""Однією рукою: додавання символів на AltGr — позначкою (AltGr вільний) або на шар, який AltGr тримає."""
import json
import tkinter as tk
from types import SimpleNamespace

import pytest

from core import altgr, personal
from core.trainer.translate import Translator

ANSI, ISO = "generic_105_alpha", "generic_105_iso"


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path / "user"))
    from uiux import app as A
    roots = []

    def start(name=ANSI, off=None):
        root = tk.Tk()
        roots.append(root)
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves(name), geometry_name=name,
                                on_layout_changed=A.make_score_display(A.STATISTIC, A.load_moves(name)))
        if off:
            assert ui.set_hand(off)
        root.update()
        return ui
    yield start
    for root in roots:
        try:
            root.destroy()
        except tk.TclError:
            pass


def _click(ui, widget, x, y):
    event = SimpleNamespace(widget=widget, x=x, y=y, x_root=widget.winfo_rootx() + x, y_root=widget.winfo_rooty() + y)
    ui._altgr_hover(widget, x, y)
    ui._key_press(event)
    ui._key_release(event)
    ui.root.update()


def _type(ui, text):
    entry = ui._altgr_entry
    assert entry is not None
    entry.delete(0, "end")
    entry.insert(0, text)
    entry.focus_force()
    ui.root.update()
    entry.event_generate("<Return>")
    ui.root.update()


def _widget(ui, pid):
    return next(s.current_key for s in ui.slots if s.current_key.key.position_id == pid)


def _free(ui):
    return [k.position_id for k in ui.layout.keys if k.layer == ui.geometry["altgr_layer"] and personal.is_filler(k.char)]


def _board(ui):
    return {k.position_id: "" if personal.is_filler(k.char) else k.char for k in ui.layout.keys}


@pytest.mark.parametrize("name", [ANSI, ISO])
def test_right_only_adds_and_removes_altgr_symbol(app, tmp_path, name):
    ui = app(name, "left")
    assert ui.geometry.get("altgr_layer") is None
    key = next(k for k in ui.layout.keys if not k.layer and len(k.char) == 1 and k.char not in ui.geometry["altgr"])
    widget = _widget(ui, key.position_id)
    _click(ui, widget, widget.size[0] - 3, 3)
    _type(ui, "—")
    assert ui.geometry["altgr"][key.char] == "—" and ui._unsaved_changes()
    upper = next(k for k in ui.layout.keys if k.layer and len(k.char) == 1 and not personal.is_filler(k.char))
    above = _widget(ui, upper.position_id)
    assert not ui._altgr_addable(above, above.size[0] - 3, 3)          # AltGr + клавіша шару — ні
    for letter in list(ui.geometry["altgr"]):
        assert ui.set_altgr_symbol(letter, "")
    path = tmp_path / "right.json"
    assert ui._save_to(path) and not ui._unsaved_changes()
    ui.root.destroy()
    again = app(name)
    assert again.hand_off == "left" and again.geometry["altgr"] == {}   # «усе прибрано» пережило перезапуск


@pytest.mark.parametrize("name", [ANSI, ISO])
def test_left_only_adds_symbol_to_altgr_layer(app, tmp_path, name):
    ui = app(name, "right")
    before, free = _board(ui), _free(ui)
    assert len(free) >= 2
    widget = _widget(ui, free[-1])
    assert "вписати символ" in ui._key_tip(widget)
    _click(ui, widget, 10, 20)
    _type(ui, "—")
    assert _board(ui) == {**before, free[-1]: "—"} and ui._unsaved_changes()
    ui.engine.score()                                                  # рушій знає новий символ
    typed = Translator({k.position_id: k.char for k in ui.layout.keys}, ui.geometry).layer_levels[2]
    assert "—" in [levels[0] for levels in typed.values()]
    path = tmp_path / "left.json"
    assert ui._save_to(path) and not ui._unsaved_changes()
    saved = _board(ui)
    ui.root.destroy()
    again = app(name)                                                   # «перезапуск»
    assert again.current_file == path and _board(again) == saved and not again._unsaved_changes()
    _click(again, _widget(again, free[-1]), 10, 20)                     # змінити, потім прибрати
    _type(again, "€")
    assert _board(again) == {**before, free[-1]: "€"}
    _click(again, _widget(again, free[-1]), 10, 20)
    _type(again, "")
    assert _board(again) == before and free[-1] in _free(again)


def test_left_only_letters_and_wrong_input(app):
    ui = app(ANSI, "right")
    spot, before = _free(ui)[0], _board(ui)
    base = next(k.char for k in ui.layout.keys if not k.layer and len(k.char) == 1)
    on3 = next(k for k in ui.layout.keys if k.layer == 2 and k.char == "ґ")
    for pid, text in ((spot, base), (spot, "аб"), (on3.position_id, "—"), (on3.position_id, "")):
        assert not ui.set_layer_symbol(pid, text)
    assert _board(ui) == before
    widget = _widget(ui, on3.position_id)
    _click(ui, widget, 10, 20)
    assert ui._altgr_entry is None                                      # літеру кліком не змінити
    second = next(k for k in ui.layout.keys if k.layer == 1 and len(k.char) == 1)
    pid, char = second.position_id, second.char
    assert ui.set_layer_symbol(spot, char)                              # літера з шару 2 — переїжджає
    assert _board(ui) == {**before, spot: char, pid: ""}


def test_open_replaces_added_symbols(app, tmp_path, monkeypatch):
    from uiux import app as A
    ui = app(ANSI, "right")
    spots, plain = _free(ui), _board(ui)
    assert ui._save_to(tmp_path / "plain.json")
    assert ui.set_layer_symbol(spots[0], "—") and ui.set_layer_symbol(spots[1], "№")
    marked = _board(ui)
    assert ui._save_to(tmp_path / "marked.json")
    errors = []
    monkeypatch.setattr(A.messagebox, "showerror", lambda *a, **k: errors.append(a))
    for file, board in (("plain", plain), ("marked", marked), ("plain", plain)):
        monkeypatch.setattr(A.filedialog, "askopenfilename", lambda f=file, **k: str(tmp_path / f"{f}.json"))
        ui.on_open()
        assert not errors and _board(ui) == board
        ui.engine.score()
    data = json.loads((tmp_path / "marked.json").read_text(encoding="utf-8"))
    next(d for d in data if d["char"] == "а")["char"] = "№"             # бракує літери — файл не береться
    assert ui.layout_file_problem(data)


def test_added_symbols_survive_layer_key_and_fingers(app):
    """Символів стільки, що з Tab як клавішею шару місця не вистачить, — нічого не губиться."""
    ui = app(ANSI, "right")
    for pid, char in zip(_free(ui), "—№€«»…§°–"):
        assert ui.set_layer_symbol(pid, char)
    symbols = sorted(filter(None, _board(ui).values()))
    ui.set_layer_key(1, 39)
    assert sorted(filter(None, _board(ui).values())) == symbols
    assert ui.set_finger_strengths({"left.pinky": 0})
    assert sorted(filter(None, _board(ui).values())) == symbols


def test_extra_symbols():
    extra = personal.extra_symbols
    assert extra([("а", 0), ("б", 1), ("—", 2), ("\ue000", 2)], ["а", "б"]) == ["—"]
    for bad in ([("а", 0)], [("а", 0), ("б", 1), ("а", 2)], [("а", 0), ("б", 1), ("—", 0)],
                [("а", 0), ("б", 1), ("—", 1), ("—", 2)], [("а", 0), ("б", 1), ("\u200b", 2)]):
        assert extra(bad, ["а", "б"]) is None
    assert altgr.clean_symbol(" Є ") == "є" and altgr.clean_symbol(" ") == ""
