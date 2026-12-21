import xml.etree.ElementTree as ET

from PIL import Image

from config.main_config import geometry_config
from core.layout_factory import build_layout
from uiux import render


def test_png_every_geometry(geometry_name, tmp_path):
    geometry = geometry_config(geometry_name)
    layout = build_layout(geometry)
    path = render.save(layout.keys, geometry, geometry_name, tmp_path / "l.png", "заголовок", "дата")
    with Image.open(path) as image:
        width, height = image.size
    cells = render.key_cells(geometry, geometry_name)
    span = max(x + w for _, x, _, w in cells)
    assert width == (span + 2 * render.MARGIN) * 2          # scale=2
    assert height > geometry["key_height"] * 3


def test_svg_is_valid_and_has_every_letter(geometry_name, tmp_path):
    geometry = geometry_config(geometry_name)
    layout = build_layout(geometry)
    path = render.save(layout.keys, geometry, geometry_name, tmp_path / "l.svg", "a & b", "")
    root = ET.parse(path).getroot()
    texts = {t.text for t in root.iter("{http://www.w3.org/2000/svg}text")}
    letters = {k.char for k in layout.keys if len(k.char) == 1}
    assert letters <= texts
    assert "a & b" in texts


def test_cli_default_layout(tmp_path, capsys):
    render.main(["-", str(tmp_path / "x.png"), "--geometry", "generic_105_alpha", "--title", "t", "--subtitle", "s"])
    assert (tmp_path / "x.png").exists()


def test_altgr_legends_in_svg():
    from config.main_config import geometry_config, start_layout
    from uiux import render
    name = "generic_105_alpha"
    svg = render.render_svg(start_layout(name).keys, geometry_config(name), name)
    for extra in geometry_config(name)["altgr"].values():
        assert f">{render.escape(extra)}</text>" in svg


def test_corne_g_on_position_in_svg():
    """Corne: ґ (шар CYR_S прошивки) — дрібно на клавіші id 10, хоч яка там літера."""
    from config.main_config import geometry_config, start_layout
    name = "corne_42"
    keys = start_layout(name).keys
    cells = render._cells(keys, geometry_config(name), name)
    marked = [c for c in cells if c["altgr"]]
    assert [c["altgr"] for c in marked] == ["ґ"]
    on10 = next(k.char for k in keys if k.position_id == 10)
    assert marked[0]["label"] == on10
    assert ">ґ</text>" in render.render_svg(keys, geometry_config(name), name)


def test_key_cells_scale_for_hidpi():
    """GUI на екрані з масштабом Windows 150%: клавіші й проміжки — у 1.5 раза більші."""
    from config.main_config import geometry_config
    from uiux.render import key_cells
    g = geometry_config("generic_105_alpha")
    plain, big = key_cells(g, "generic_105_alpha"), key_cells(g, "generic_105_alpha", 1.5)
    for (_, x, y, w), (_, bx, by, bw) in zip(plain, big):
        assert abs(bx - 1.5 * x) <= 1 and abs(by - 1.5 * y) <= 1 and abs(bw - 1.5 * w) <= 1


def test_one_hand_three_layers_row_or_wrap_by_screen():
    """ANSI/ISO лише лівою — 3 шари. Влазять в екран (1920) — поруч, в один ряд (стовпчиком вікно
    вище за 1080); не влазять (1366) — третій шар під основним, без порожнього ряду зверху."""
    from core import personal
    for name in ("generic_105_alpha", "generic_105_iso"):
        _, _, derived = personal.personal_setup(
            name, personal.Personal(hand=personal.HandProfile(disabled="right")))
        assert derived["layers"] == 3

        def layout(max_width):
            cells = render.key_cells(derived, name, max_width=max_width)
            by_layer = {}
            for p, x, y, _ in cells:
                by_layer.setdefault(p.get("layer", 0), []).append((x, y))
            return max(x + w for _, x, _, w in cells), by_layer

        for wide in (None, 1800):
            width, by_layer = layout(wide)
            assert width <= 1800
            assert {y for _, y in by_layer[2]} <= {y for _, y in by_layer[1]}     # один ряд панелей
            assert min(x for x, _ in by_layer[2]) > max(x for x, _ in by_layer[1])
        width, by_layer = layout(1366 - 120)
        assert width < 1200
        base_bottom = max(y for _, y in by_layer[0]) + derived["key_height"]
        assert min(y for _, y in by_layer[2]) == base_bottom + render.LAYER_GAP
        assert min(x for x, _ in by_layer[2]) >= min(x for x, _ in by_layer[0])
