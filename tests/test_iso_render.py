"""ISO-клавіатура на картинці, дошці й схемі тренажера: Enter буквою «Г» на два ряди (h, shape: iso_enter)."""

import os

import pytest
from PIL import Image

from config.main_config import geometry_config, start_layout
from uiux import render

ISO = "generic_105_iso"
ENTER, BKSL = 41, 35


def _cell(name, pid):
    return next(c for c in render.key_cells(geometry_config(name), name) if c[0]["id"] == pid)


def test_iso_enter_is_two_rows_with_notch():
    g = geometry_config(ISO)
    pos, x, y, width = _cell(ISO, ENTER)
    height = render.cell_height(pos, g)
    assert height == 2 * g["key_height"] + render.GAP
    notch_w, notch_h = render.cell_notch(pos, g)
    assert notch_h == height - g["key_height"]
    # колона Enter (нижній ряд) починається праворуч від \\ у домашньому ряду, з тим самим проміжком
    bpos, bx, by, bw = _cell(ISO, BKSL)
    assert by == y + g["key_height"] + render.GAP
    assert x + notch_w - (bx + bw) == render.GAP
    # прямокутна клавіша — без вирізу; масштаб — пропорційно
    assert render.cell_notch(bpos, g) is None and render.cell_height(bpos, g) == g["key_height"]
    assert abs(render.cell_height(pos, g, 1.5) - 1.5 * height) <= 1


def test_cell_rects_and_text_center():
    assert render.cell_rects(60, 50, None) == [(0, 0, 60, 50)]
    assert render.cell_rects(80, 106, (14, 56)) == [(0, 0, 80, 50), (14, 0, 80, 106)]
    assert render.text_center(80, 106, (14, 56)) == (47, 53)
    assert render.inset_rects([(0, 0, 10, 10)], 2) == [(2, 2, 8, 8)]


def test_iso_png_has_empty_notch(tmp_path):
    g = geometry_config(ISO)
    path = render.save(start_layout(ISO).keys, g, ISO, tmp_path / "iso.png", "t", "s")
    pos, x, y, width = _cell(ISO, ENTER)
    notch_w, notch_h = render.cell_notch(pos, g)
    height = render.cell_height(pos, g)
    s = 2
    ox, oy = render.MARGIN + x, render.MARGIN + render.TITLE_H + y
    with Image.open(path) as image:
        rgb = image.convert("RGB")
        panel = rgb.getpixel((1, 1))
        # виріз (лівий нижній кут; ліва його частина — під \\ домашнього ряду) — фон; колона й верх — клавіша
        gap_x = ox + notch_w - render.GAP // 2
        assert rgb.getpixel((gap_x * s, (oy + height - notch_h // 2) * s)) == panel
        assert rgb.getpixel(((ox + width - 10) * s, (oy + height - 10) * s)) != panel
        assert rgb.getpixel(((ox + 10) * s, (oy + 25) * s)) != panel
        assert image.size[1] > (render.MARGIN + render.TITLE_H + y + height) * s


def test_iso_svg_draws_enter_label_and_lsgt():
    g = geometry_config(ISO)
    svg = render.render_svg(start_layout(ISO).keys, g, ISO)
    assert ">Enter ⏎</text>" in svg and ">AltGr</text>" not in svg   # службові — як на ANSI
    assert render.MOD_LABELS[ISO] == render.MOD_LABELS["generic_105_alpha"]


tk = pytest.importorskip("tkinter")
needs_display = pytest.mark.skipif(not os.environ.get("DISPLAY") and os.name != "nt",
                                   reason="немає дисплея (запусти через xvfb-run)")


@needs_display
@pytest.mark.parametrize("smooth", ["1", "0"])
def test_iso_board_enter_widget(monkeypatch, smooth):
    """Дошка: Enter — віджет на два ряди без рамки Tk (рамку й «Г» малює полотно), під сусідами."""
    monkeypatch.setenv("UKR_SMOOTH", smooth)
    from uiux import app as A
    root = tk.Tk()
    try:
        ui = A.LayoutBuilderApp(root, A.STATISTIC, A.MOVES_CONFIG,
                                on_layout_changed=A.make_score_display(A.STATISTIC, A.MOVES_CONFIG),
                                geometry_name=ISO)
        root.update()
        slot = next(s for s in ui.slots if s.id == ENTER)
        widget = slot.current_key
        assert slot.notch and widget.notch == slot.notch
        assert widget.winfo_height() == slot.height > ui.key_height * 2
        assert int(widget.cget("highlightthickness")) == 0
        assert widget.find_withtag("shape")
        bksl = next(s for s in ui.slots if s.id == BKSL).current_key
        order = [str(w) for w in root.tk.splitlist(root.tk.call("winfo", "children", str(ui.board)))]
        assert order.index(str(widget)) < order.index(str(bksl))     # виріз не закриває «\\»
        x, y = A.render.text_center(*widget.size, widget.notch)
        assert widget.coords(widget.text_id) == [x, y]
        # board вистачає під нижній ряд
        assert int(ui.board.cget("height")) >= max(s.y + s.height for s in ui.slots)
    finally:
        root.destroy()
