"""Готові українські розкладки (core/known_layouts.py) і вікно «Порівняння» (core/comparison.py, uiux/compare_window.py)."""
import json
import os
import re
from pathlib import Path

import pytest

from config.main_config import geometry_config, start_layout
from core import comparison, known_layouts as kl
from core.layout_factory import build_layout

ROOT = Path(__file__).resolve().parents[1]
ABC = set("абвгґдеєжзиіїйклмнопрстуфхцчшщьюя")


@pytest.fixture(autouse=True)
def fresh():
    """add_file змінює список спільного Comparison — кожному тесту свій."""
    comparison.for_geometry.cache_clear()


def test_every_layout_types_the_whole_alphabet():
    assert [k.name for k in kl.known_layouts()] == ["Мастіка 2", "Манжара", "Шарапівка", "КПІ",
                                                  "ergoLAY 1ґ4", "ergoLAY 2а18", "Мастіка-Корне 2",
                                                  "Мастіка 24"]
    for known in kl.known_layouts():
        base, extra = set(known.chars.values()), set(known.altgr.values())
        if known.keyboard == kl.CORNE:
            extra |= {"ґ"}                                     # закріплена за клавішею (altgr_positions)
        assert ABC <= base | extra and not base & extra, known.name
        assert len(known.chars) == len(base)
        assert set(known.spare) == set(known.altgr.values())                       # на порожніх клавішах — рівно те, що лише на AltGr
        assert not set(known.spare.values()) & set(known.chars)


@pytest.mark.parametrize("geometry_name", [*kl.GEOMETRIES, "corne_42", "dactyl"])
def test_board_has_the_symbols_of_the_mode(geometry_name):
    """Скорер вимагає рівно той самий набір символів, що й у режимі."""
    geometry = geometry_config(geometry_name)
    want = sorted(k.char for k in start_layout(geometry_name).keys)
    assert kl.for_geometry(geometry_name)
    for known in kl.for_geometry(geometry_name):
        layout = kl.board_layout(known, geometry)
        assert sorted(k.char for k in layout.keys) == want, known.name
        chars = {k.position_id: k.char for k in layout.keys}
        assert kl.match_board(chars, geometry_name) is known
        altgr = known.board_altgr(geometry.get("altgr") or {})
        assert known.altgr.items() <= altgr.items()
        assert "'" in {*altgr.values(), *chars.values()}       # апостроф є чим набрати
        assert set(altgr) <= set(known.chars.values())


def test_comparison_matches_handoff_numbers():
    data = comparison.Comparison("generic_105_alpha")
    assert list(data.sources)[:2] == [kl.YCUKEN, "Мастіка"]
    ergo = data.result("ergoLAY 2а18")
    assert ergo["altgr_share"] == pytest.approx(4.0, abs=0.1) and set(ergo["altgr"]) == set("єфйїжщґ")
    assert data.result(kl.YCUKEN)["axes"]["sfb"]["value"] == pytest.approx(18.2, abs=0.05)
    # дошка з копіями літер ergoLAY оцінюється як справжня ergoLAY
    geometry = geometry_config("generic_105_alpha")
    known = next(k for k in kl.known_layouts() if k.name == "ergoLAY 2а18")
    chars = {k.position_id: k.char for k in kl.board_layout(known, geometry).keys}
    assert data.board(chars, geometry, "дошка")["axes"] == ergo["axes"]


@pytest.mark.parametrize("geometry_name", ["generic_105_alpha", "generic_105_iso", "corne_42", "dactyl"])
def test_every_keyboard_can_be_compared(geometry_name):
    data = comparison.Comparison(geometry_name)
    assert data.default in data.sources
    assert (kl.YCUKEN in data.sources) == (geometry_name in kl.GEOMETRIES)
    for name in data.sources:
        assert data.result(name)["coverage"] > 99


def test_no_redirects_layout_has_fewer_redirects():
    data = comparison.Comparison("generic_105_alpha")
    ours, default = (data.result(n)["axes"]["redirect"]["value"] for n in ("Мастіка 2", "Мастіка"))
    assert ours < 0.65 * default


def test_corne_layout_matches_reported_numbers():
    data = comparison.Comparison("corne_42")
    axes = data.result("Мастіка-Корне 2")["axes"]
    assert {a: round(axes[a]["value"], 1) for a in ("redirect", "sfb", "rolls", "alternation")} == {
        "redirect": 3.5, "sfb": 2.5, "rolls": 30.6, "alternation": 56.2}
    for data in (data, comparison.Comparison("dactyl")):       # ґ пораховано на обох
        assert data.result("Мастіка-Корне 2")["coverage"] == pytest.approx(data.result(data.default)["coverage"])


def test_add_file(tmp_path):
    data = comparison.Comparison("generic_105_alpha")
    good = ROOT / "config/layout_standard_B.json"
    assert data.add_file(good, "B") == "B" and data.add_file(good, "B") == "B"      # той самий файл — без копії
    twin = tmp_path / "B.json"
    twin.write_bytes(good.read_bytes())
    assert data.add_file(twin, "B") == "B (2)"
    before = list(data.sources)
    bad = tmp_path / "bad.json"
    for text in ("не json", "[1, 2]", '{"a": 1}', "null", '[{"position_id": 999, "char": "а"}]',
                 '[{"position_id": 0, "char": "а"}]'):
        bad.write_text(text, encoding="utf-8")
        with pytest.raises(ValueError):
            data.add_file(bad, "bad")
    with pytest.raises(ValueError, match="однієї руки"):
        data.add_file(ROOT / "config/layout_standard_one_hand_left.json", "ліва")
    assert list(data.sources) == before


@pytest.mark.parametrize("target, accepted", [
    ("generic_105_alpha", {"generic_105_alpha"}), ("generic_105_iso", {"generic_105_alpha", "generic_105_iso"}),
    ("corne_42", {"corne_42"}), ("dactyl", {"corne_42", "dactyl"})])
def test_files_of_other_keyboards_are_refused(tmp_path, target, accepted):
    """id клавіш Corne — підмножина ANSI: без перевірки файл відкрився б, а бали були б безглузді."""
    for source in ("generic_105_alpha", "generic_105_iso", "corne_42", "dactyl"):
        path = tmp_path / f"{source}.json"
        path.write_text(json.dumps([{"position_id": k.position_id, "char": k.char}
                                    for k in start_layout(source).keys]), encoding="utf-8")
        if source in accepted:
            kl.read_layout(path, geometry_config(target), target)
        else:
            with pytest.raises(kl.LayoutFileError, match="іншої клавіатури"):
                kl.read_layout(path, geometry_config(target), target)


def test_build_ships_the_data():
    spec = (ROOT / "packaging/ukr_layout.spec").read_text(encoding="utf-8")
    for name in ("evaluator_scale.json", "ukrainian_layouts.json"):
        assert re.search(rf'"{re.escape(name)}"', spec)


# --- вікно
tk = pytest.importorskip("tkinter")
needs_display = pytest.mark.skipif(not os.environ.get("DISPLAY") and os.name != "nt", reason="немає дисплея")


@pytest.fixture
def ui():
    from uiux import app as A
    root = tk.Tk()
    app = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("generic_105_alpha"), geometry_name="generic_105_alpha",
                             on_layout_changed=A.make_score_display(A.STATISTIC, A.load_moves("generic_105_alpha")))
    root.update()
    yield app
    root.destroy()


def chars_of(app):
    return {k.position_id: k.char for k in app.layout.keys}


@needs_display
def test_window_follows_board_and_picks(ui, monkeypatch):
    from uiux import app as A, polar
    monkeypatch.setattr(A.messagebox, "askyesnocancel", lambda *a, **k: False)
    window = ui.show_comparison()
    assert ui.show_comparison() is window                      # друге натискання — те саме вікно
    assert window.slots == {kl.YCUKEN: 1} and window.canvas.find_withtag("axis")
    assert window.cells["На дошці", "sfb"] == "79" and window.cells[kl.YCUKEN, "sfb"] == "0"
    # не більше трьох; колір (слот) не міняється, коли зняли іншу
    assert window.toggle("КПІ") and window.toggle("Манжара") and not window.toggle("Шарапівка")
    assert window.picks["Шарапівка"].cget("state") == "disabled"
    window.toggle(kl.YCUKEN)
    assert window.slots == {"КПІ": 2, "Манжара": 3}
    assert len(set(polar.COLORS)) == 4
    # «На дошку»: дошка, AltGr-символи, штраф і графік
    window.to_board["ergoLAY 1ґ4"].cget("command")()
    known = next(k for k in kl.known_layouts() if k.name == "ergoLAY 1ґ4")
    assert all(chars_of(ui)[i] == c for i, c in known.board_chars().items())
    assert ui.geometry["altgr"]["р"] == "ф" and ui.ready_layout_name() == "ergoLAY 1ґ4"
    assert re.search(r"Штраф: \d", ui.status_var.get())
    assert window.cells["На дошці", "sfb"] == "67" and "AltGr" in window.note.cget("text")
    # переставили дві клавіші — числа за дошкою
    a, b = ui.layout.keys[5], ui.layout.keys[30]
    a.char, b.char = b.char, a.char
    before = dict(window.cells)
    ui._notify_layout_changed()
    assert window.cells != before and ui.ready_layout_name() is None
    # інша клавіатура — свій список
    ui.on_mode("corne_42")
    assert list(window.picks) == ["Мастіка-Корне", "Мастіка-Корне 2", "Мастіка 24"]
    window.close()
    ui._notify_layout_changed()                                # закрите вікно не заважає


@needs_display
def test_previews_keep_their_size(ui, monkeypatch):
    """Мініатюри однакові при 1–4 розкладках; чотири — у два ряди; малий екран — прокрутка."""
    from uiux import widgets
    monkeypatch.setattr(widgets, "screen_room", lambda win: 2000)      # у CI екран 1024x768 — там прокрутка одразу
    window = ui.show_comparison()

    def look():
        ui.root.update()
        cells = [m.master.grid_info() for m in window.minis.values()]
        return {(m.winfo_reqwidth(), m.winfo_reqheight()) for m in window.minis.values()}, [
            (c["row"], c["column"]) for c in cells]
    size, _ = look()
    assert len(size) == 1
    window.toggle("КПІ")
    assert look() == (size, [(0, 0), (0, 1), (0, 2)])
    three, width = window.win.winfo_reqheight(), window.win.winfo_reqwidth()
    window.toggle("Манжара")
    assert look() == (size, [(0, 0), (0, 1), (1, 0), (1, 1)])
    assert window.win.winfo_reqheight() > three
    # ширина вікна не залежить від того, скільки розкладок вибрано
    for name in ("Манжара", "КПІ", kl.YCUKEN, "Мастіка", "ergoLAY 1ґ4", "ergoLAY 2а18"):
        window.toggle(name)
        ui.root.update()
        assert window.win.winfo_reqwidth() == width, list(window.slots)
    for name in list(window.slots):
        window.toggle(name)
    for name in (kl.YCUKEN, "КПІ", "Манжара"):
        window.toggle(name)
    monkeypatch.setattr(widgets, "screen_room", lambda win: 600)
    window.refresh()
    assert window.scroll.scrolls and window.win.winfo_reqheight() <= 600 and window.scroll.bar.winfo_manager()
    monkeypatch.setattr(widgets, "screen_room", lambda win: 2000)
    window.toggle("Манжара")
    assert not window.scroll.scrolls and not window.scroll.bar.winfo_manager()
    assert look()[0] == size and window.win.winfo_reqheight() == three


@needs_display
def test_board_survives_save_and_search_symbols(ui, monkeypatch, tmp_path):
    """Готова розкладка -> «Зберегти» -> «Відкрити»: літери й AltGr ті самі."""
    from uiux import app as A
    monkeypatch.setattr(A.messagebox, "askyesnocancel", lambda *a, **k: False)
    ui.on_known_layout("ergoLAY 2а18")
    chars, altgr = chars_of(ui), dict(ui.geometry["altgr"])
    path = tmp_path / "ergo.json"
    assert ui._save_to(path)
    ui.on_default_layout()
    assert chars_of(ui) != chars
    monkeypatch.setattr(A.filedialog, "askopenfilename", lambda *a, **k: str(path))
    ui.on_open()
    assert chars_of(ui) == chars and dict(ui.geometry["altgr"]) == altgr
    # Скасувати — дошка лишається
    monkeypatch.setattr(A.messagebox, "askyesnocancel", lambda *a, **k: None)
    ui.on_known_layout("КПІ")
    assert chars_of(ui) == chars


@needs_display
def test_corne_layout_on_the_board(ui, monkeypatch):
    from uiux import app as A
    monkeypatch.setattr(A.messagebox, "askyesnocancel", lambda *a, **k: False)
    monkeypatch.setattr(tk.Menu, "tk_popup", lambda *a, **k: None)
    ui.on_mode("corne_42")
    start = chars_of(ui)
    if ui.button_files:
        menu = ui.show_file_menu()
        at = menu.index("    Інші українські")
        assert menu.entrycget(at, "state") == "normal"
        inner = menu.nametowidget(menu.entrycget(at, "menu"))
        assert [inner.entrycget(i, "label") for i in range(inner.index("end") + 1)] == ["Мастіка-Корне 2", "Мастіка 24"]
    ui.on_known_layout("Мастіка-Корне 2")
    known = kl.for_geometry("corne_42")[0]
    assert all(chars_of(ui)[i] == c for i, c in known.chars.items()) and ui.ready_layout_name() == known.name
    assert not ui.geometry.get("altgr") and ui.geometry["altgr_positions"]
    ui.on_default_layout()
    assert chars_of(ui) == start                               # стартова лишилась та сама


@needs_display
def test_training_with_every_ready_layout(ui, monkeypatch):
    """«Тренування» відкривається з кожною готовою розкладкою, і всю абетку можна набрати."""
    from core.trainer.translate import X11_KEYCODES, Translator
    from uiux import app as A
    monkeypatch.setattr(A.messagebox, "askyesnocancel", lambda *a, **k: False)
    for mode in ("generic_105_alpha", "corne_42"):
        ui.on_mode(mode)
        for known in kl.for_geometry(mode):
            ui.on_known_layout(known.name)
            window = ui.on_train()
            ui.root.update()
            assert window.chars == chars_of(ui), known.name
            assert ABC <= set(window.chars.values()) | set(window.altgr.values()), known.name
            window.win.destroy()
            if mode == "generic_105_alpha":
                table = Translator(chars_of(ui), ui.geometry)
                assert ABC <= {table.translate(code, "", 0) for code in X11_KEYCODES}, known.name
                through_altgr = {table.translate(code, "", 0x80) for code in X11_KEYCODES}
                assert set(known.altgr.values()) <= through_altgr, known.name


@needs_display
def test_menu_and_one_hand(ui, monkeypatch):
    popups = []      # tk_popup на Windows — модальний цикл меню: у CI ніхто його не закриє
    monkeypatch.setattr(tk.Menu, "tk_popup", lambda self, *a, **k: popups.append(self))
    menu = ui.show_ukrainian_menu()
    assert popups == [menu]
    assert [menu.entrycget(i, "label") for i in range(menu.index("end") + 1)] == [
        kl.YCUKEN, *(k.name for k in kl.for_geometry("generic_105_alpha"))]
    window = ui.show_comparison()
    assert ui.set_hand("left")
    assert not window.exists() and ui.button_compare.cget("state") == "disabled"
    assert ui.show_comparison() is None
    assert ui.set_hand(None)
    assert ui.button_compare.cget("state") == "normal"
    assert json.loads((ROOT / "config/ukrainian_layouts.json").read_text(encoding="utf-8"))["layouts"]


@needs_display
def test_window_shows_the_result_of_a_search(ui):
    """Start -> Stop: вікно відкрите весь час і показує знайдену розкладку."""
    import time

    def wait(done, seconds):
        end = time.monotonic() + seconds
        while not done() and time.monotonic() < end:
            ui.root.update()
            time.sleep(0.01)
    window = ui.show_comparison()
    ui.set_geometry(ui.geometry_name, layout=build_layout(ui.geometry))      # від ЙЦУКЕН є що поліпшувати
    assert window.cells["На дошці", "sfb"] == "0"
    ui.toggle_optimization()
    wait(lambda: False, 3)
    assert ui.processor.is_running
    ui.toggle_optimization()
    wait(lambda: window.cells["На дошці", "sfb"] != "0", 20)
    assert not ui.processor.is_running and window.cells["На дошці", "sfb"] != "0"


@needs_display
def test_bad_file_is_refused_in_window(ui, monkeypatch, tmp_path):
    from uiux import compare_window as W
    window, shown = ui.show_comparison(), []
    monkeypatch.setattr(W.messagebox, "showerror", lambda title, text, **k: shown.append(text))
    monkeypatch.setattr(W.filedialog, "askopenfilename", lambda **k: str(tmp_path / "нема.json"))
    window.on_add_file()
    assert shown and list(window.slots) == [kl.YCUKEN]
    monkeypatch.setattr(W.filedialog, "askopenfilename", lambda **k: str(ROOT / "config/layout_standard_B.json"))
    window.on_add_file()
    assert window.slots["layout_standard_B"] == 2 and "layout_standard_B" not in window.to_board
    # мініатюра — літери файлу на своїх клавішах
    mini = window.minis["layout_standard_B"]
    data = json.loads((ROOT / "config/layout_standard_B.json").read_text(encoding="utf-8"))
    letters = {i: c for i, c in kl.default_chars(ui.geometry).items() if len(c) == 1}
    assert sorted(mini.itemcget(i, "text") for i in mini.find_withtag("char")) == sorted(
        d["char"] for d in data if d["position_id"] in letters)
    assert not mini.find_withtag("altgr")
    # вибрано вже три — файл стає замість останньої
    window.toggle("КПІ")
    window.on_add_file()                                       # той самий файл уже на графіку
    assert window.slots == {kl.YCUKEN: 1, "layout_standard_B": 2, "КПІ": 3}
    window.add_path(ROOT / "config/layout_standard_A.json")
    assert window.slots == {kl.YCUKEN: 1, "layout_standard_B": 2, "layout_standard_A": 3}
    window.toggle("layout_standard_B")
    window.toggle("ergoLAY 1ґ4")
    mini = window.minis["ergoLAY 1ґ4"]
    assert {mini.itemcget(i, "text") for i in mini.find_withtag("altgr")} == set("фжїйґщ")


@needs_display
def test_my_layouts_menu(ui, monkeypatch, tmp_path):
    """Меню «Мої розкладки»: підтеки — підменю, лише файли цієї клавіатури; клік — на графік."""
    from uiux import compare_window as W
    popups = []
    monkeypatch.setattr(tk.Menu, "tk_popup", lambda self, *a, **k: popups.append(self))
    monkeypatch.setattr(W, "layouts_dir", lambda: tmp_path)
    window = ui.show_comparison()
    menu = window.show_my_layouts()
    assert popups == [menu] and menu.index("end") == 0 and menu.entrycget(0, "state") == "disabled"

    good = (ROOT / "config/layout_standard_B.json").read_bytes()
    corne = json.dumps([{"position_id": k.position_id, "char": k.char} for k in start_layout("corne_42").keys])
    folder = tmp_path / "Менше зламів"
    folder.mkdir()
    for name in ("літер 21", "літер 9"):
        (folder / f"{name}.json").write_bytes(good)
    (tmp_path / "моя.json").write_bytes(good)
    (tmp_path / "corne.json").write_text(corne, encoding="utf-8")
    menu = window.show_my_layouts()
    assert [menu.type(i) for i in range(menu.index("end") + 1)] == ["cascade", "separator", "command"]
    assert menu.entrycget(0, "label") == "Менше зламів" and menu.entrycget(2, "label") == "моя"
    inner = menu.nametowidget(menu.entrycget(0, "menu"))
    assert [inner.entrycget(i, "label") for i in (0, 1)] == ["літер 9", "літер 21"]
    inner.invoke(0)
    assert window.slots == {kl.YCUKEN: 1, "літер 9": 2} and "літер 9" in window.minis
    window.show_my_layouts().invoke(2)
    assert window.slots["моя"] == 3
    window.toggle("моя")                                       # зняли — зі списку зник, з меню повертається
    assert "моя" not in window.picks and "літер 9" in window.picks
    window.show_my_layouts().invoke(2)
    assert window.slots["моя"] == 3 and "моя" in window.picks
