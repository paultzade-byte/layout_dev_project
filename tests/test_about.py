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
    assert text.startswith("Required Notice: " + about.REQUIRED_NOTICE)
    assert "PolyForm Noncommercial License 1.0.0" in text


def test_docs_exist():
    for path in about.DOCS.values():
        assert (ROOT / path).is_file(), path


def test_version_is_semver():
    assert re.fullmatch(r"\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?", about.VERSION)


def test_doc_target_local_or_repo(tmp_path, monkeypatch):
    from uiux import about as ui_about
    assert ui_about.doc_target("LICENSE") == (ROOT / "LICENSE").resolve().as_uri()
    monkeypatch.setattr(ui_about, "docs_dir", lambda: tmp_path)       # поруч з програмою файлу нема
    assert ui_about.doc_target("TERMS.md") == about.doc_url("TERMS.md")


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
        assert w.win.grab_current() is None                    # не модальне
        # друге ⓘ — те саме вікно, нового не відкриває
        assert ui_about.AboutWindow.show(root, program) is w
        assert sum(isinstance(c, tk.Toplevel) for c in root.winfo_children()) == 1
        # посилання на документи: ліцензія — локальний файл з кореня репо
        assert len(w.links) == len(about.DOCS) + 2
        w.links[0].event_generate("<Button-1>")
        assert opened == [(ROOT / "LICENSE").resolve().as_uri()]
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
