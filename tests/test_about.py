"""«Про програму» (ⓘ): версія, ліцензія, документи (core/about.py) і вікно (uiux/about.py).
GUI-тести потребують дисплея: локально — xvfb-run."""
import os
import re
from pathlib import Path

import pytest

from core import about

ROOT = Path(__file__).resolve().parents[1]
needs_display = pytest.mark.skipif(not os.environ.get("DISPLAY") and os.name != "nt",
                                   reason="немає дисплея (запусти через xvfb-run)")


def test_license_has_required_notice():
    text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert text.startswith("Required Notice: " + about.REQUIRED_NOTICE + "\nRequired Notice: "
                           + about.OFFICIAL_NOTICE + "\n")
    assert "PolyForm Noncommercial License 1.0.0" in text


def test_docs_exist():
    for path in about.DOCS.values():
        assert (ROOT / path).is_file(), path


def test_version_is_semver():
    assert re.fullmatch(r"\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?", about.VERSION)


def test_doc_target_is_repo_page():
    from uiux import about as ui_about
    assert ui_about.doc_target("LICENSE") == about.doc_url("LICENSE")


@needs_display
@pytest.mark.parametrize("program", sorted(about.PROGRAMS))
def test_about_window(program, monkeypatch):
    import tkinter as tk
    from uiux import about as ui_about
    opened = []
    monkeypatch.setattr(ui_about.webbrowser, "open", opened.append)
    root = tk.Tk()
    try:
        w = ui_about.AboutWindow.show(root, program)
        root.update()
        assert w.win.winfo_ismapped()
        assert about.VERSION in w.version_label.cget("text")
        assert w.title_label.cget("text") == about.PROGRAMS[program][0]
        assert not hasattr(w, "close_button")                   # закрити — лише системний ✕ і Esc
        assert w.part_label is None
        # весь набір, поточна програма — «ви тут»
        assert list(w.suite_rows) == [key for key, *_ in about.SUITE]
        here = [k for k, row in w.suite_rows.items() if "ви тут" in row.cget("text")]
        assert here == [program]
        assert w.win.grab_current() is None                    # не модальне
        # друге ⓘ — те саме вікно, нового не відкриває
        assert ui_about.AboutWindow.show(root, program) is w
        assert sum(isinstance(c, tk.Toplevel) for c in root.winfo_children()) == 1
        # посилання на документи: ліцензія — локальний файл з кореня репо
        assert len(w.links) == len(about.DOCS) + 2
        w.links[0].event_generate("<Button-1>")
        assert opened == [about.doc_url("LICENSE")]
        w.win.event_generate("<Escape>")
        root.update()
        assert not w.exists()
        # після закриття — нове вікно
        w2 = ui_about.AboutWindow.show(root, program)
        assert w2 is not w and w2.exists()
    finally:
        root.destroy()


@needs_display
def test_info_button_in_stats_app(tmp_path):
    import tkinter as tk
    from uiux import stats_app as S
    root = tk.Tk()
    try:
        app = S.StatsApp(root, str(tmp_path))
        root.update()
        assert app.button_about.cget("text") == "ⓘ"
        assert app.button_about.winfo_rootx() > app.button_cpu.winfo_rootx()
        assert about.VERSION in root.title()
        app.button_about.cget("command")()
        root.update()
        assert root._about_window.exists() and root._about_window.program == "ukr-stats"
    finally:
        root.destroy()


@needs_display
def test_info_button_in_optimizer():
    import tkinter as tk
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.MOVES_CONFIG,
                                on_layout_changed=A.make_score_display(A.STATISTIC, A.MOVES_CONFIG),
                                geometry_name="corne_42")
        root.update()
        width = root.winfo_width()
        ui.on_mode("generic_105_alpha")
        root.update()
        # ⓘ — найправіша у верхньому ряду, ↺-кнопки лівіше; ряд не ширший за вікно
        assert ui.button_about.winfo_rootx() > ui.button_ycuken.winfo_rootx() > ui.button_default.winfo_rootx()
        assert ui.mode_bar.winfo_reqwidth() < root.winfo_width()
        assert about.VERSION in root.title()
        ui.button_about.cget("command")()
        root.update()
        assert root._about_window.exists() and root._about_window.program == "ukr-layout"
        ui.on_mode("corne_42")
        root.update()
        assert ui.button_about.winfo_ismapped() and root.winfo_width() == width
    finally:
        root.destroy()


def test_suite_lists_every_program():
    keys = [key for key, *_ in about.SUITE]
    assert set(about.PROGRAMS) <= set(keys) and "web" in keys
    terms = (ROOT / "TERMS.md").read_text(encoding="utf-8")
    for _key, title, _where, _what in about.SUITE:
        assert title in terms


@needs_display
def test_info_button_in_every_trainer_window(tmp_path, monkeypatch):
    """ⓘ є в «Тренуванні», «Графіках», «Телефоні», «Пошуку цитати»: вікно — дочірнє (grab модального
    вікна його не блокує) і каже, що це частина оптимізатора."""
    import tkinter as tk
    from uiux import app as A, phone, quote_search as QS, trainer_charts as C
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("generic_105_alpha"),
                                geometry_name="generic_105_alpha")
        root.update()
        tw = ui.on_train()
        root.update()

        def check(owner, part):
            assert owner.button_about.cget("text") == "ⓘ"
            owner.button_about.cget("command")()
            root.update()
            w = owner.win._about_window
            assert w.exists() and w.program == "ukr-layout" and w.part == part
            assert str(w.win).startswith(str(owner.win) + ".")       # дочірнє до вікна з ⓘ
            assert part in w.part_label.cget("text") and "Оптимізатор розкладки" in w.part_label.cget("text")
            # «Ви у вікні…» — над заголовком (назва й опис програми поспіль), сірим
            assert w.part_label.winfo_rooty() < w.title_label.winfo_rooty()
            from uiux.theme import TEXT_DIM
            assert w.part_label.cget("fg") == TEXT_DIM
            w.close()
            root.update()

        # ⓘ — найправіша у верхньому ряду тренажера
        assert tw.button_about.winfo_rootx() > tw.button_translate.winfo_rootx()
        check(tw, "Тренування")
        cw = C.open_charts(tw)
        root.update()
        check(cw, "Графіки")
        cw.close()
        pw = phone.open_phone(tw)
        root.update()
        check(pw, "Телефон")
        pw.close()
        root.update()
        QS.open_search(tw)
        root.update()
        check(tw.quote_search, "Пошук цитати")
        tw.quote_search.close()
        tw.close()
    finally:
        root.destroy()


@needs_display
def test_info_button_in_live_widget(monkeypatch):
    import tkinter as tk
    from uiux import live_widget as L
    monkeypatch.setattr(L.Reader, "start", lambda self: None)     # клавіатуру в тесті не читаємо
    root = tk.Tk()
    try:
        widget = L.LiveWidget(root)
        root.update()
        assert widget.about_btn.cget("text") == "ⓘ"
        widget.about_btn.event_generate("<Button-1>")
        root.update()
        w = root._about_window
        assert w.exists() and w.program == "ukr-live" and w.part is None
        assert int(w.win.attributes("-topmost"))                  # не ховається під віджетом
    finally:
        root.destroy()


@needs_display
def test_about_scrolls_only_when_screen_too_low(monkeypatch):
    """Масштаб Windows 200% на 2560×1600: «Про програму» вище за екран — прокрутка, і вікно
    не вище за залишок екрана; на звичайному екрані — без смуги прокрутки."""
    import tkinter as tk
    from uiux import about as ui_about, widgets
    root = tk.Tk()
    try:
        # «екран» задаємо самі: у CI на Windows справжній — 1024×768, там і так прокрутка
        monkeypatch.setattr(widgets, "screen_room", lambda win: 100000)
        w = ui_about.AboutWindow(root)
        root.update()
        assert not w.scroll.scrolls and not w.scroll.bar.winfo_ismapped()
        full = w.scroll.body.winfo_reqheight()
        w.close()
        monkeypatch.setattr(widgets, "screen_room", lambda win: full // 2)
        w = ui_about.AboutWindow(root)
        root.update()
        assert w.scroll.scrolls and w.scroll.bar.winfo_ismapped()
        assert w.win.winfo_height() <= full // 2
        assert w.links[-1].winfo_exists()          # посилання внизу — досяжні прокруткою
        w.close()
    finally:
        root.destroy()
