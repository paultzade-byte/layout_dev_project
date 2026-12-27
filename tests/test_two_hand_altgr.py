"""AltGr обома руками: бік (правий AltGr / лівий Alt) і символи на ньому — core/altgr.py, дошка, файл, експорт."""
import json
import shutil
import subprocess
import tkinter as tk
from types import SimpleNamespace

import pytest

from config import settings
from config.main_config import CONFIG_DIR, geometry_config
from core import altgr, export

ANSI, ISO = "generic_105_alpha", "generic_105_iso"


# --- логіка ---------------------------------------------------------------
@pytest.mark.parametrize("name", [ANSI, ISO])
def test_side_moves_only_the_altgr_key(name):
    base = geometry_config(name)
    left = altgr.with_side(base, "left")
    assert altgr.side_of(base) == "right" and altgr.side_of(left) == "left"
    assert [p["id"] for p in left["positions"]] == [p["id"] for p in base["positions"]]
    changed = [(a, b) for a, b in zip(base["positions"], left["positions"]) if a != b]
    assert len(changed) == 1
    old, new = changed[0]
    assert (new["id"], new["default"]) == (old["id"], old["default"])
    assert new["finger"] == "L_thumb" and new["x"] < 2.25 < old["x"]
    assert altgr.with_side(base, "right") is base


def test_keyboards_without_altgr_key_have_no_side():
    for name in ("corne_42", "dactyl"):
        geometry = geometry_config(name)
        assert altgr.key_id(geometry) is None and altgr.with_side(geometry, "left") is geometry


def test_side_from_data_ignores_garbage():
    assert altgr.side_from_data([{"altgr_side": "left"}]) == "left"
    for bad in (None, {}, [1], [{"altgr_side": "up"}], [{"altgr_side": ["left"]}], [{"char": "а"}]):
        assert altgr.side_from_data(bad) is None


def test_with_symbol():
    start = {"г": "ґ", "і": "ї"}
    assert altgr.with_symbol(start, "е", " є ") == {**start, "е": "є"}
    assert altgr.with_symbol(start, "е", "Є")["е"] == "є"
    assert altgr.with_symbol(start, "е", "і\u0308".replace("і", "\u0456"))["е"] == "ї"     # складена ї
    assert altgr.with_symbol(start, "к", "ґ") == {"і": "ї", "к": "ґ"}                       # переїхав
    assert altgr.with_symbol(start, "г", "") == {"і": "ї"}
    assert start == {"г": "ґ", "і": "ї"}
    for bad in ("аб", "е", "\u200b", "😀"):
        with pytest.raises(ValueError):
            altgr.with_symbol(start, "е", bad)
    full = {chr(0x430 + i): chr(0x41 + i) for i in range(altgr.layout_codec.MAX_ALTGR)}
    with pytest.raises(ValueError):
        altgr.with_symbol(full, "я", "є")
    assert altgr.with_symbol(full, "а", "є")["а"] == "є"                                    # заміна — можна


# --- експорт ----------------------------------------------------------------
def _chars():
    return export.load_chars(CONFIG_DIR / "layout_standard_A.json")


def test_export_left_side(tmp_path):
    export.export_all(_chars(), altgr.with_side(geometry_config(ANSI), "left"), tmp_path / "l")
    export.export_all(_chars(), geometry_config(ANSI), tmp_path / "r")
    read = lambda side, name: (tmp_path / side / name).read_text(encoding="utf-8")     # noqa: E731
    assert "level3(lalt_switch)" in read("l", "ukr_optimized.xkb")
    assert "level3(ralt_switch)" in read("r", "ukr_optimized.xkb")
    left, right = read("l", "README.txt"), read("r", "README.txt")
    assert "Ctrl+лівий Alt" in left and "win_space_toggle" in left and "alt_shift_toggle" not in left
    assert "SharpKeys" not in right and "alt_shift_toggle" in right and "правий Alt;" in right


@pytest.mark.skipif(not (shutil.which("xkbcomp") and shutil.which("setxkbmap")), reason="нема xkbcomp/setxkbmap")
def test_left_xkb_compiles(tmp_path):
    symbols = tmp_path / "xkb" / "symbols"
    symbols.mkdir(parents=True)
    km = export.keymap(_chars(), geometry_config(ANSI))
    (symbols / "ukr_optimized").write_text(export.xkb_text(km, side="left"), encoding="utf-8")
    source = subprocess.run(["setxkbmap", "-I", str(tmp_path / "xkb"), "-layout", "us,ukr_optimized", "-print"],
                            capture_output=True, text=True, check=True).stdout
    out = tmp_path / "out.xkb"
    result = subprocess.run(["xkbcomp", "-w", "1", "-xkb", f"-I{tmp_path / 'xkb'}", "-", str(out)],
                            input=source, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    lalt = out.read_text().split("key <LALT>")[1].split("};")[0]
    assert "Alt_L" in lalt and "ISO_Level3_Shift" in lalt         # латиниця — Alt, наша група — AltGr


# --- дошка --------------------------------------------------------------------
@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path / "user"))
    from uiux import app as A
    roots = []

    def start(name=ANSI):
        root = tk.Tk()
        roots.append(root)
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves(name), geometry_name=name,
                                on_layout_changed=A.make_score_display(A.STATISTIC, A.load_moves(name)))
        root.update()
        return ui
    yield start
    for root in roots:
        try:
            root.destroy()
        except tk.TclError:
            pass


def _widget(ui, char):
    return next(s.current_key for s in ui.slots if s.current_key.key.char == char)


def _click(ui, widget, x, y, dx=0):
    event = lambda d: SimpleNamespace(widget=widget, x=x + d, y=y, x_root=widget.winfo_rootx() + x + d,     # noqa: E731
                                      y_root=widget.winfo_rooty() + y)
    ui._key_press(event(0))
    if dx:
        ui._key_motion(event(dx))
    ui._key_release(event(dx))
    ui.root.update()


@pytest.mark.parametrize("name", [ANSI, ISO])
def test_click_altgr_key_chooses_side(app, monkeypatch, name):
    popups = []
    monkeypatch.setattr(tk.Menu, "tk_popup", lambda self, *a, **k: popups.append(self))
    ui = app(name)
    chars = {k.position_id: k.char for k in ui.layout.keys}
    symbols, status = dict(ui.geometry["altgr"]), ui.status_var.get()
    space = next(s for s in ui.slots if s.id == 36)
    key = _widget(ui, "CE")
    assert key.current_slot.x > space.x
    _click(ui, key, 10, 10)
    popups[-1].invoke(0)                                   # «AltGr зліва (лівий Alt)»
    ui.root.update()
    space, altgr_slots = next(s for s in ui.slots if s.id == 36), [s for s in ui.slots if s.id == 37]
    assert len(altgr_slots) == 1 and altgr_slots[0].x + altgr_slots[0].width <= space.x
    assert altgr_slots[0].current_key.key.hand.name == "LEFT"
    assert {k.position_id: k.char for k in ui.layout.keys} == chars and ui.geometry["altgr"] == symbols
    assert ui.status_var.get() == status                   # штраф той самий
    assert "зліва" in ui._key_tip(altgr_slots[0].current_key)
    assert altgr.side_of(geometry_config(name)) == "right"  # спільна геометрія ціла
    assert ui.place_altgr("right") and next(s for s in ui.slots if s.id == 37).x > space.x


def test_side_saved_and_restored_after_restart(app, tmp_path):
    ui = app()
    assert not ui._unsaved_changes()
    ui.place_altgr("left")
    assert ui._unsaved_changes()
    path = tmp_path / "left.json"
    assert ui._save_to(path) and not ui._unsaved_changes()
    entry = next(d for d in json.loads(path.read_text(encoding="utf-8")) if d["position_id"] == 37)
    assert entry["altgr_side"] == "left" and entry["char"] == "CE"
    ui.root.destroy()
    again = app()                                          # «перезапуск»
    assert again.current_file == path and altgr.side_of(again.geometry) == "left"
    assert not again._unsaved_changes()
    # однією рукою й назад — бік той самий; інша клавіатура — свій бік
    assert again.set_hand("left") and not again.place_altgr("right")
    assert again.set_hand(None) and altgr.side_of(again.geometry) == "left"
    assert again.set_geometry(ISO) and altgr.side_of(again.geometry) == "right"
    assert again.set_geometry(ANSI) and altgr.side_of(again.geometry) == "left"


def test_start_in_one_hand_then_both_takes_side_from_file(app, tmp_path):
    ui = app()
    ui.place_altgr("left")
    ui._save_to(tmp_path / "left.json")
    ui.root.destroy()
    settings.save(hand_off="left")
    ui = app()
    assert ui.hand_off == "left"
    assert ui.set_hand(None) and altgr.side_of(ui.geometry) == "left"


def test_open_file_sets_side(app, tmp_path, monkeypatch):
    ui = app()
    right, left, old = (tmp_path / f"{n}.json" for n in ("right", "left", "old"))
    ui._save_to(right)
    ui.place_altgr("left")
    ui._save_to(left)
    old.write_text(json.dumps([{k: v for k, v in d.items() if k != "altgr_side"}
                               for d in json.loads(left.read_text(encoding="utf-8"))]), encoding="utf-8")
    from uiux.app_parts import files
    for path, side in ((right, "right"), (left, "left"), (old, "left"), (right, "right"), (old, "right")):
        monkeypatch.setattr(files.filedialog, "askopenfilename", lambda p=path, **k: str(p))
        ui.on_open()
        assert ui.current_file == path and altgr.side_of(ui.geometry) == side     # старий — як було
    # файл ANSI в режимі ISO — теж
    assert ui.set_geometry(ISO)
    monkeypatch.setattr(files.filedialog, "askopenfilename", lambda **k: str(left))
    ui.on_open()
    assert ui.current_file == left and altgr.side_of(ui.geometry) == "left"


def test_corner_plus_adds_edits_removes(app):
    ui = app()
    w = _widget(ui, "к")
    x, y = w.winfo_width() - 5, 6
    ui._altgr_hover(w, x, y)
    assert w.shown(w.altgr_id) == "+"
    ui._altgr_hover(w, 3, w.winfo_height() - 3)
    assert w.shown(w.altgr_id) == ""
    _click(ui, w, x, y)
    entry = ui._altgr_entry
    assert entry is not None and entry.get() == ""
    assert not ui._commit_altgr("к", "аб") and ui._altgr_entry is entry      # помилка — поле лишається
    assert ui._commit_altgr("к", "₴") and ui._altgr_entry is None
    assert ui.geometry["altgr"]["к"] == "₴" and w.shown(w.altgr_id) == "₴"
    # клік по символу — змінити; наступний натиск деінде закриває поле
    box = w.bbox(w.altgr_id)
    _click(ui, w, (box[0] + box[2]) // 2, (box[1] + box[3]) // 2)
    assert ui._altgr_entry.get() == "₴"
    _click(ui, _widget(ui, "а"), 5, 40)
    assert ui._altgr_entry is None
    assert ui.set_altgr_symbol("к", "") and "к" not in ui.geometry["altgr"]
    assert w.shown(w.altgr_id) == ""


def test_corner_not_offered_where_it_makes_no_sense(app):
    ui = app()
    w = _widget(ui, "к")
    x, y = w.winfo_width() - 5, 6
    assert ui._altgr_addable(w, x, y)
    w.is_frozen = w.key.is_frozen = True
    assert not ui._altgr_addable(w, x, y)
    w.is_frozen = w.key.is_frozen = False
    _click(ui, w, x, y, dx=30)                             # потягнув за кут — перетягування, не поле
    assert ui._altgr_entry is None
    tab = _widget(ui, "Tab")
    assert not ui._altgr_addable(tab, tab.winfo_width() - 5, 6)
    assert ui.set_geometry("corne_42")
    assert not any(ui._altgr_editable(s.current_key) or ui._is_altgr_key(s.current_key) for s in ui.slots)
    assert ui.set_geometry(ANSI) and ui.set_hand("left")
    editable = [s.current_key.key for s in ui.slots if ui._altgr_editable(s.current_key)]
    assert editable and not any(k.layer for k in editable)   # однією рукою — лише основний шар


def test_removing_all_symbols_survives_restart(app, tmp_path):
    ui = app()
    for letter in list(ui.geometry["altgr"]):
        assert ui.set_altgr_symbol(letter, "")
    assert ui._save_to(tmp_path / "none.json") and not ui._unsaved_changes()
    ui.root.destroy()
    assert app().geometry["altgr"] == {}


def test_added_symbol_reaches_export_and_trainer(app, tmp_path):
    from core import trainer
    ui = app()
    assert ui.set_altgr_symbol("к", "₴")
    chars = export.chars_from_keys(ui.layout.keys)
    level = next(v for v in export.keymap(chars, ui.geometry).values() if v[0] == "к")
    assert level[2] == "₴"
    assert "₴" in trainer.key_outputs("к", ui.geometry["altgr"])
    ui._save_to(tmp_path / "a.json")
    ui.root.destroy()
    assert app().geometry["altgr"]["к"] == "₴"


def test_empty_symbols_marker_only_with_both_hands(app, tmp_path):
    """Однією рукою порожній altgr — не «усе прибрано»: порожнього поля у файлі нема."""
    ui = app()
    ui._set_altgr({})
    both, one = tmp_path / "both.json", tmp_path / "one.json"
    ui._save_to(both)
    assert ui.set_hand("right")
    ui.geometry["altgr"] = {}
    ui._save_to(one)
    has = lambda p: any("altgr" in d for d in json.loads(p.read_text(encoding="utf-8")))     # noqa: E731
    assert has(both) and not has(one)
