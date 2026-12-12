"""uiux/smooth.py — згладжені ковпачки й кнопки через PIL (замість полігонів Tk без антиаліасингу)."""
import os
import tkinter as tk

import pytest

from uiux import smooth

needs_display = pytest.mark.skipif(not os.environ.get("DISPLAY") and os.name != "nt",
                                   reason="потрібен дисплей (xvfb-run)")

WHITE, BLACK = (255, 255, 255), (0, 0, 0)


def test_render_corner_is_antialiased():
    """Кут заокругленого прямокутника — з проміжними відтінками, не лише фон / заливка."""
    img = smooth.render(40, 40, WHITE, (("r", (0, 0, 40, 40), 12.0, "#000000", "", 0.0),))
    assert img.getpixel((20, 20)) == BLACK
    assert img.getpixel((0, 0)) == WHITE
    corner = {img.getpixel((x, y)) for x in range(6) for y in range(6)}
    assert any(p not in (WHITE, BLACK) for p in corner)


def test_render_outline_inside_box():
    """Рамка — всередині box (край картинки — колір рамки, центр — заливка)."""
    img = smooth.render(30, 20, WHITE, (("r", (0, 0, 30, 20), 0.0, "#ffffff", "#000000", 2.0),))
    assert img.getpixel((15, 0)) == BLACK and img.getpixel((15, 19)) == BLACK
    assert img.getpixel((15, 10)) == WHITE


def test_render_gradient_top_to_bottom():
    img = smooth.render(20, 40, WHITE, (("g", (0, 0, 20, 40), 0.0, "#ffffff", "#000000", 0.0),))
    top, mid, bottom = (img.getpixel((10, y))[0] for y in (1, 20, 38))
    assert top > mid > bottom


def test_disable_env(monkeypatch):
    monkeypatch.setenv("UKR_SMOOTH", "0")
    assert not smooth.enabled()
    monkeypatch.setenv("UKR_SMOOTH", "1")
    assert smooth.enabled()


@needs_display
def test_shape_put_and_cache():
    root = tk.Tk()
    try:
        c = tk.Canvas(root, bg="#123456", width=50, height=50)
        for _ in range(2):
            c.delete("cap")
            smooth.forget(c, "cap")
            s = smooth.Shape()
            s.rrect((5, 5, 45, 45), 8, fill="#ff0000")
            item = s.put(c, "cap")
        assert c.type(item) == "image" and c.coords(item) == [5.0, 5.0]
        assert len(c.find_withtag("cap")) == 1
        img = c._smooth_images["cap"]
        s2 = smooth.Shape()
        s2.rrect((5, 5, 45, 45), 8, fill="#ff0000")
        s2.put(c, "other")
        assert c._smooth_images["other"] is img          # той самий малюнок — з кешу
    finally:
        root.destroy()


@needs_display
def test_round_button_corners_use_canvas_bg():
    """Кути кнопки змішуються з тлом canvas, не з кольором кнопки (RoundButton.cget('bg') — колір кнопки)."""
    from uiux.widgets import RoundButton
    root = tk.Tk()
    try:
        frame = tk.Frame(root, bg="#000000")
        b = RoundButton(frame, text="x", command=lambda: None, bg="#ffffff", parent_bg="#000000",
                        style="tint", radius=8)
        b.pack()
        root.update()
        item = b.find_withtag("face")[0]
        img = b.itemcget(item, "image")
        r, g, bl = (int(v) for v in root.tk.call(img, "get", 0, 0))
        assert max(r, g, bl) < 40          # кут — чорний фон, а не біла кнопка
    finally:
        root.destroy()
