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


# --- вбудовані шрифти скінів (assets/fonts, uiux.theme.register_fonts) ---

def test_bundled_fonts_present_with_license():
    """Кожна родина: Regular + Bold і OFL.txt з копірайтом; список = scripts/make_fonts.py."""
    import importlib.util
    from pathlib import Path
    from uiux import theme
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("make_fonts", root / "scripts" / "make_fonts.py")
    mf = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mf)
    assert mf.FAMILIES == theme.BUNDLED_FONTS
    notices = (root / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    for folder, (family, prefix) in theme.BUNDLED_FONTS.items():
        d = theme.fonts_dir() / folder
        for style in ("Regular", "Bold"):
            f = d / f"{prefix}-{style}.ttf"
            assert f.exists() and f.read_bytes()[:4] == b"\x00\x01\x00\x00", f
        ofl = (d / "OFL.txt").read_text(encoding="utf-8")
        assert "SIL OPEN FONT LICENSE Version 1.1" in ofl and ofl.startswith("Copyright")
        assert "Reserved Font Name" not in ofl.splitlines()[0]
        assert family in notices


def test_skin_fonts_are_bundled_or_os_default():
    """Шрифти скінів на Linux / Windows — вбудовані або штатні з «Ностальгії» (не випадкові)."""
    from uiux import theme
    bundled = {f for f, _ in theme.BUNDLED_FONTS.values()}
    allowed = bundled | {theme.NOSTALGIA["font"][p] for p in ("linux", "win32")} \
        | {theme.NOSTALGIA["mono"][p] for p in ("linux", "win32")}
    for name, skin in theme.SKINS.items():
        merged = theme.merged_skin(skin)
        for key in ("font", "mono", "display"):
            for plat in ("linux", "win32"):
                if key in merged:
                    assert merged[key][plat] in allowed, (name, key, plat)


@pytest.mark.skipif(not __import__("sys").platform.startswith("linux"), reason="fontconfig — Linux")
@needs_display
def test_registered_fonts_visible_to_tk():
    from tkinter import font as tkfont
    from uiux import theme
    assert theme.REGISTERED_FONTS == {f for f, _ in theme.BUNDLED_FONTS.values()}
    root = tk.Tk()
    try:
        families = set(tkfont.families(root))
        assert theme.REGISTERED_FONTS <= families
        assert tkfont.Font(root, family="Manrope", size=12).actual("family") == "Manrope"
    finally:
        root.destroy()


def test_unregistered_bundled_font_falls_back(monkeypatch, tmp_path):
    """Шрифт не підключився (macOS, немає файлів) — штатний шрифт ОС, не випадковий від Tk."""
    from uiux import theme
    assert theme.register_fonts(tmp_path) == set()
    monkeypatch.setattr(theme, "REGISTERED_FONTS", set())
    assert theme._font_or_default("Golos Text", "font") == theme.NOSTALGIA["font"][theme._PLATFORM]
    assert theme._font_or_default("Ubuntu", "font") == "Ubuntu"
