"""Векторна шестерня (uiux/widgets.gear_points) і її згладжене малювання (uiux/smooth polygon / ellipse)."""
import math

import pytest

from uiux import smooth, widgets


def test_gear_points_shape():
    pts = widgets.gear_points(0, 0, 10)
    radii = [math.hypot(x, y) for x, y in pts]
    assert max(radii) == pytest.approx(10) and min(radii) == pytest.approx(10 * widgets.GEAR_ROOT)
    tips = [p for p, r in zip(pts, radii) if r == pytest.approx(10)]
    assert len(tips) == 2 * widgets.GEAR_TEETH
    top = min(tips, key=lambda p: p[1])                     # перший зубець — угорі, симетрично
    assert top[1] < -9 and any(x == pytest.approx(-top[0]) and y == pytest.approx(top[1]) for x, y in tips)


def test_gear_inset_is_inside():
    outer = widgets.gear_points(0, 0, 40)
    inner = widgets.gear_points(0, 0, 40, inset=1.5)
    assert max(math.hypot(x, y) for x, y in inner) == pytest.approx(38.5)
    assert min(math.hypot(x, y) for x, y in inner) < min(math.hypot(x, y) for x, y in outer)
    # дрібна шестерня: зубець вужчий за дві лінії — лишається суцільним (лише дуга западин)
    tiny = widgets.gear_points(0, 0, 10, inset=1.5)
    assert max(math.hypot(x, y) for x, y in tiny) == pytest.approx(10 * widgets.GEAR_ROOT - 1.5)


def test_smooth_polygon_and_ellipse_render():
    pytest.importorskip("PIL")
    shape = smooth.Shape()
    shape.polygon(widgets.gear_points(20, 20, 16), "#000000")
    shape.ellipse((14, 14, 26, 26), "#ffffff")
    x0, y0, x1, y1 = shape.bounds()
    ops = tuple((k, (b[0] - x0, b[1] - y0, b[2] - x0, b[3] - y0), r, f,
                 tuple((x - x0, y - y0) for x, y in o) if k == "p" else o, w) for k, b, r, f, o, w in shape.ops)
    img = smooth.render(x1 - x0, y1 - y0, (255, 255, 255), ops)
    cx, cy = (20 - x0, 20 - y0)
    assert img.getpixel((cx, cy)) == (255, 255, 255)           # отвір — кольором обличчя
    assert max(img.getpixel((cx, cy - 13))) < 8                # тіло шестерні (LANCZOS дає ±1)
    edge = {img.getpixel((x, y)) for x in range(img.width) for y in range(img.height)}
    assert any(0 < c[0] < 255 for c in edge)                   # краї згладжені
