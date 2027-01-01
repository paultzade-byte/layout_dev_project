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


def test_one_hand_layers_are_close_but_do_not_overlap():
    """Шари однієї руки стоять щільно: у ряду між ними щонайменше LAYER_GAP, а десь — рівно стільки
    (пробіл під літерами шари не розсуває); жодні дві клавіші не накладаються."""
    from config.main_config import GEOMETRIES
    from core import personal
    for name in GEOMETRIES:
        for off in ("left", "right"):
            _, _, derived = personal.personal_setup(
                name, personal.Personal(hand=personal.HandProfile(disabled=off)))
            h = derived["key_height"]
            cells = render.key_cells(derived, name)
            gaps = []
            for i, (p, x, y, w) in enumerate(cells):
                for q, x2, y2, w2 in cells[i + 1:]:
                    if abs(y - y2) < h and p.get("layer", 0) != q.get("layer", 0):
                        gaps.append(max(x2 - x - w, x - x2 - w2))
            assert gaps and render.LAYER_GAP <= min(gaps) <= render.LAYER_GAP + 1, (name, off, min(gaps))


def test_one_hand_three_layers_arrangement_and_fit():
    """ANSI/ISO лише лівою — 3 шари. per_row=None — усі в ряд; 2 — третій під основним, без
    порожнього ряду зверху. layer_arrangement: широкий екран — в ряд як є; вузький — стовпчиком;
    екран автора (1920x1080, шкала 1.35) — в ряд без зменшення; 1500x850 — зменшується (fit < 1) і влазить."""
    from core import personal
    from uiux.widgets import BOARD_CHROME_H, BOARD_SIDE_ROOM, SCREEN_BOTTOM, TITLE_BAR
    for name in ("generic_105_alpha", "generic_105_iso"):
        _, _, derived = personal.personal_setup(
            name, personal.Personal(hand=personal.HandProfile(disabled="right")))
        assert derived["layers"] == 3

        def by_layer(per_row):
            out = {}
            for p, x, y, _ in render.key_cells(derived, name, per_row=per_row):
                out.setdefault(p.get("layer", 0), []).append((x, y))
            return out

        row = by_layer(None)
        assert {y for _, y in row[2]} <= {y for _, y in row[1]}
        assert min(x for x, _ in row[2]) > max(x for x, _ in row[1])
        wrapped = by_layer(2)
        base_bottom = max(y for _, y in wrapped[0]) + derived["key_height"]
        assert min(y for _, y in wrapped[2]) == base_bottom + render.LAYER_GAP

        def room(w, h, scale):
            return w - BOARD_SIDE_ROOM * scale, h - (SCREEN_BOTTOM + TITLE_BAR + BOARD_CHROME_H) * scale

        assert render.layer_arrangement(derived, name, 1.0, *room(2560, 1440, 1.0)) == (None, 1.0)
        assert render.layer_arrangement(derived, name, 1.0, *room(1100, 1200, 1.0)) == (2, 1.0)
        assert render.layer_arrangement(derived, name, 1.35, *room(1920, 1080, 1.35)) == (None, 1.0)
        per_row, fit = render.layer_arrangement(derived, name, 1.35, *room(1500, 850, 1.35))
        assert 0.6 < fit < 1
        cells = render.key_cells(derived, name, 1.35 * fit, per_row)
        rw, rh = room(1500, 850, 1.35)
        assert max(x + w for _, x, _, w in cells) <= rw
        assert max(y + render.cell_height(p, derived, 1.35 * fit) for p, _, y, _ in cells) <= rh + 1
    assert render.layer_arrangement({"layers": None}, "x", 1.0, 100, 100) == (None, 1.0)


def test_picture_without_thumb_keys(geometry_name):
    """Картинка — без службових клавіш великих пальців (автор, 2027-01-01); решта на місці."""
    from config.main_config import start_layout
    g = geometry_config(geometry_name)
    thumbs = [p for p in g["positions"] if p.get("role") == "mod" and p["finger"].endswith("thumb")]
    cells = render._cells(start_layout(geometry_name).keys, g, geometry_name)
    assert thumbs and len(cells) == len(g["positions"]) - len(thumbs)
    assert min(c["x"] for c in cells) == 0 and min(c["y"] for c in cells) == 0


def test_picture_keeps_thumb_that_holds_layer():
    from core import personal
    _, _, d = personal.personal_setup("corne_42", personal.Personal(hand=personal.HandProfile(disabled="right")))
    assert d.get("layer_keys")
    shown = render.without_thumbs(render.key_cells(d, "corne_42"), d)
    assert set(d["layer_keys"].values()) <= {pos["id"] for pos, *_ in shown}
