"""Кнопки з клавіатури (uiux.keynav) і Esc у тренажері — «той самий рядок з початку»."""
import os
from types import SimpleNamespace

import pytest

tk = pytest.importorskip("tkinter")
needs_display = pytest.mark.skipif(not os.environ.get("DISPLAY") and os.name != "nt",
                                   reason="немає дисплея (xvfb-run)")


@needs_display
def test_tab_arrows_enter_space_and_disabled_skip():
    from uiux import keynav
    from uiux.widgets import RoundButton
    root = tk.Tk()
    try:
        hits = []
        top, bottom = tk.Frame(root), tk.Frame(root)
        top.pack(); bottom.pack()
        a = RoundButton(top, text="A", command=lambda: hits.append("a"))
        b = RoundButton(top, text="B", command=lambda: hits.append("b"))
        off = RoundButton(top, text="off", command=lambda: hits.append("off"))
        c = RoundButton(bottom, text="C", command=lambda: hits.append("c"))
        none = RoundButton(bottom, text="без команди")          # як «Частота»: лише затискання
        for w in (a, b, off):
            w.pack(side="left")
        c.pack(side="left"); none.pack(side="left")
        off.config(state="disabled")
        root.update()
        assert keynav.nearest(a, 1, 0) is b                     # → у тому ж ряду
        assert keynav.nearest(b, 1, 0) is None                  # вимкнену пропускає
        assert keynav.nearest(a, 0, 1) is c                     # ↓ на ряд нижче
        assert keynav.nearest(c, 0, -1) in (a, b)
        assert set(keynav.focusables(root)) == {a, b, c}
        assert a.tk_focusNext() is b and b.tk_focusNext() is c  # Tab: off і «без команди» — повз
        a._key_invoke(); b._space()
        off._key_invoke()
        assert hits == ["a", "b"]
        a.focus_force(); root.update()
        assert a._focused
        b.focus_force(); root.update()
        assert b._focused and not a._focused
        keynav.typing_window(root)
        assert b._space() is None and hits == ["a", "b"]        # у тренажері пробіл — друк
    finally:
        root.destroy()


@needs_display
def test_trainer_escape_restarts_line(tmp_path, monkeypatch):
    monkeypatch.setenv("LAYOUT_USER_DIR", str(tmp_path))
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.load_moves("generic_105_alpha"),
                                geometry_name="generic_105_alpha")
        root.update()
        tw = ui.on_train()
        root.update()
        tw.translate = False
        for mode in ("words", "quotes"):
            tw._set_mode(mode)
            text = tw.session.text
            for ch in text[:3]:
                tw._on_key(SimpleNamespace(keysym="x", keycode=0, char=ch, state=0))
            assert tw.session.pos == 3
            tw.win.event_generate("<Escape>")
            root.update()
            assert tw.win.winfo_exists(), "Esc більше не закриває вікно"
            assert tw.session.text == text and tw.session.pos == 0, mode
        assert tw._on_key(SimpleNamespace(keysym="Tab", keycode=23, char="\t", state=0)) is None
        tw.close()
    finally:
        root.destroy()
