"""Картинка розкладки (PNG через Pillow, або SVG) для будь-якої геометрії.

Той самий код — для кнопки «Скрін» у GUI і з командного рядка:

    python -m uiux.render LAYOUT.json OUT.png [--geometry NAME] [--title ТЕКСТ]
    python -m uiux.render - OUT.svg --geometry generic_105_alpha   # типова розкладка

LAYOUT.json — у форматі Rec>> ([{"position_id", "char", "is_frozen"}]).
`altgr` геометрії (AltGr+літера) малюється дрібно в правому верхньому куті.
Pillow, без браузера/inkscape — щоб працювало і в зібраному exe.
"""

import argparse
import json
import math
import sys
from datetime import datetime
from html import escape
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from uiux import finger_marks, keycap, smooth, theme
# Картинки (кнопки «Скрін», «На клаву», CLI) — у кольорах увімкненого скіна (автор, 2027-01-01);
# інший на один раз — змінна UKR_SKIN.
from uiux.keycap import OFF_FACE, OFF_STRIPE, OFF_TEXT
from uiux.theme import FROZEN_BG, FROZEN_FG, KEY_FACE, KEY_LINE, KEY_STYLE, KEY_TEXT, PANEL, SLOT, TEXT, TEXT_DIM, blend

RADIUS = 3 if KEY_STYLE == "fill" else min(theme.RADIUS, 8)     # кути клавіш на картинці

GAP = 6               # відстань між клавішами (як у GUI)
SPLIT_GAP = 400       # зсув правої половини спліта (як у GUI)
MARGIN = 10
TITLE_H = 34          # смуга заголовка над клавішами
FOOTER_H = 46         # рядок під дошкою (навантаження пальців на тепловій мапі)
# Риска орієнтира на F і J (position "homing" у geometry.json): ширина, товщина, відступ від низу (px).
HOMING_W, HOMING_H, HOMING_BOTTOM = 14, 3, 5
# AltGr-символ у правому верхньому куті: відступ від правого краю клавіші (px). Було 5 — на скінах з
# товстою рамкою / заокругленим кутом символ лягав на межу (автор, 2026-12-21: на 3–4 px лівіше)
ALTGR_INSET = 9
ALTGR_TOP = 4     # відступ згори на дошці (було 2: крапки ї лягали на верхню рамку в riso)

# Підписи службових клавіш (role: mod). У corne_42 мітки в geometry.json
# переплутані (WORKLOG «Наступні кроки» 4): 33 — Backspace, 36 — пробіл.
MOD_LABELS = {
    "corne_42": {"SPA": "⌫", "CE": "␣"},
    # Dactyl: службові назви довші за 1 символ — щоб не рахувались літерами
    "dactyl": {"BSPC": "⌫", "SHFT": "⇧", "SPC": "␣"},
    # LAG — лівий Alt як AltGr (лише однією рукою, geometry.json one_hand_positions)
    "generic_105_alpha": {"Shft": "⇧ Shift", "SPA": "", "CE": "AltGr", "LAG": "AltGr", "Enter": "Enter ⏎"},
}
# ISO — ті самі службові клавіші, що ANSI (same_ids_as у geometry.json)
MOD_LABELS["generic_105_iso"] = MOD_LABELS["generic_105_alpha"]

# Шрифти шукаються за іменем файлу в системних теках (Linux, Windows, macOS).
TEXT_FONTS = ("Ubuntu-B.ttf", "DejaVuSans-Bold.ttf", "segoeuib.ttf", "arialbd.ttf", "Arial Bold.ttf")
SYMBOL_FONTS = ("DejaVuSans-Bold.ttf", "DejaVuSans.ttf", "seguisym.ttf", "Apple Symbols.ttf", "arialbd.ttf")
SVG_FONT = "Ubuntu, 'DejaVu Sans', 'Segoe UI', Arial, sans-serif"


LAYER_GAP = 60   # px між шарами на дошці / картинці (однією рукою)
LAYERS_PER_ROW = 2   # панелей шарів у ряд, коли всі поруч не влазять в екран (layer_arrangement)


def layer_side(geometry: dict) -> int:
    """Куди від основного шару малювати шари однієї руки: +1 праворуч (ліва рука), -1 ліворуч (права)."""
    hands = {p.get("hand") for p in geometry["positions"] if not p.get("layer") and p.get("role") != "mod"}
    return -1 if hands == {"R"} else 1


def layer_captions(geometry: dict, geometry_name: str, scale: float = 1.0,
                   per_row: int | None = None) -> list[tuple[str, int, int]]:
    """[(підпис, x центру, y верху шару)] — «шар N · утримуй <клавішу>» над кожним шаром однієї руки."""
    by_id = {p["id"]: p for p in geometry["positions"]}
    held = {int(layer): by_id.get(pid, {}) for layer, pid in (geometry.get("layer_keys") or {}).items()}
    groups: dict[int, list] = {}
    for pos, x, y, width in key_cells(geometry, geometry_name, scale, per_row):
        if pos.get("layer"):
            groups.setdefault(pos["layer"], []).append((x, y, width))
    out = []
    for layer, cells in sorted(groups.items()):
        holder = held.get(layer, {})
        name = holder_name(holder, geometry_name)
        x0, x1 = min(x for x, _, _ in cells), max(x + w for x, _, w in cells)
        out.append((f"шар {layer + 1} · утримуй {name}", (x0 + x1) // 2, min(y for _, y, _ in cells)))
    return out


def holder_name(holder: dict, geometry_name: str) -> str:
    """Назва клавіші, що тримає шар, для підписів: «пробіл», «AltGr зліва», «Caps»…"""
    from core.personal import altgr_side
    if holder.get("types_space"):
        return "пробіл"
    name = MOD_LABELS.get(geometry_name, {}).get(holder.get("default", ""), holder.get("default", ""))
    side = altgr_side(holder)
    if side:
        return f"{name} {'зліва' if side == 'left' else 'справа'}"
    return name or "великий палець"



def layer_arrangement(geometry: dict, geometry_name: str, scale: float,
                      room_w: float, room_h: float) -> tuple[int | None, float]:
    """(per_row, fit) для дошки однієї руки з шарами на екрані room_w x room_h px: розстановка
    (усі шари в ряд або по LAYERS_PER_ROW, наступні — під основним), за якої дошку треба
    зменшувати найменше, і множник fit <= 1 до scale, щоб вона влізла (1 — влазить як є).
    Без шарів — (None, 1.0). Автор, 2026-12-21: на 1920x1080 зі шкалою 1.35 три шари не влазили
    ні в ряд (ширина), ні стовпчиком (висота)."""
    if not geometry.get("layers") or geometry["layers"] < 2:
        return None, 1.0
    options = [None] + ([LAYERS_PER_ROW] if geometry["layers"] > LAYERS_PER_ROW else [])
    best = (None, -1.0)
    for per_row in options:
        cells = key_cells(geometry, geometry_name, 1.0, per_row)
        w = max(x + cw for _, x, _, cw in cells)
        h = max(y + cell_height(pos, geometry) for pos, _, y, _ in cells)
        fit = min(1.0, room_w / (w * scale), room_h / (h * scale))
        if fit > best[1] + 1e-9:
            best = (per_row, fit)
    return best


def _layer_span(raw, h: int, side: int) -> int:
    """Крок між сусідніми шарами: найменший, за якого в кожному ряду між клавішами шарів лишається
    LAYER_GAP. Пробіл і AltGr нижче за літери шарів, тож шари не відсувають (автор, 2026-12-22)."""
    need = 0
    for a, ax, ay, aw in raw:
        for b, bx, by, bw in raw:
            steps = b.get("layer", 0) - a.get("layer", 0)
            if steps > 0 and abs(ay - by) < h:        # той самий ряд (Dactyl — зі зсувом колонок)
                overlap = ax + aw - bx if side > 0 else bx + bw - ax
                need = max(need, math.ceil((overlap + LAYER_GAP) / steps))
    return need


def _arrange_layers(raw, base, h: int, side: int, per_row: int):
    """Панелі шарів: по per_row у ряд (основний — перший), ряд r — під попереднім; верх найвищої
    клавіші ряду — на base_top + r * row_h (без порожніх рядів зверху: шар 3 без клавіші в ряду цифр)."""
    span = _layer_span(raw, h, side) * side
    base_top = min(y for _, y, _ in base)
    row_h = max(y for _, y, _ in base) + h + LAYER_GAP - base_top
    tops: dict[int, int] = {}
    for pos, _, y, _ in raw:
        r = pos.get("layer", 0) // per_row
        tops[r] = min(tops.get(r, y), y)

    def place(pos, x, y):
        layer = pos.get("layer", 0)
        r = layer // per_row
        return x + (layer % per_row) * span, y + (base_top + r * row_h - tops[r] if r else 0)
    return [(pos, *place(pos, x, y), width) for pos, x, y, width in raw]


def key_cells(geometry: dict, geometry_name: str, scale: float = 1.0,
              per_row: int | None = None) -> list[tuple[dict, int, int, int]]:
    """[(position, x, y, width)] — верхній лівий кут і ширина клавіші в px,
    від (0, 0) дошки. Та сама сітка, що й у GUI (LayoutBuilderApp.build_grid).
    scale — множник (GUI: theme.ui_scale() на екранах з масштабом Windows).

    stages: 0 — рівна сітка по col; 1 — col + offset_x (px);
    2 — x і w в одиницях клавіші u (звичайна ANSI-клавіатура).
    offset_y (px) позиції — вертикальний зсув (стаггер колонок Dactyl);
    split_gap геометрії — зсув правої половини (Corne — SPLIT_GAP за назвою)."""
    w, h = geometry["key_width"], geometry["key_height"]
    pitch_x, pitch_y = w + GAP, h + GAP
    stages = geometry["stages"]
    split_gap = geometry.get("split_gap", SPLIT_GAP if geometry_name == "corne_42" else 0)
    raw = []
    for pos in geometry["positions"]:
        width = w
        if stages == 2:
            x = round(pos["x"] * pitch_x)
            width = round(pos.get("w", 1) * pitch_x) - GAP
        elif stages in (0, 1):
            x = pos["col"] * pitch_x + (pos.get("offset_x", 0) if stages == 1 else 0)
        else:
            raise KeyError(f"невідоме stages={stages}")
        if pos.get("hand") == "R":
            x += split_gap
        raw.append((pos, x, pos["row"] * pitch_y + pos.get("offset_y", 0), width))
    # шари (персональний профіль, core/personal.py): копія половини збоку від основної, з
    # проміжком LAYER_GAP у кожному ряду — лише на показ (у скорері це та сама фізична клавіша). Основний шар
    # лишається на боці своєї руки: права — шари ліворуч, ліва — праворуч
    # per_row — скільки панелей у ряд (None — усі в один ряд); наступні — під основним.
    # Який вибрати під екран — layer_arrangement
    base = [(x, y, width) for pos, x, y, width in raw if not pos.get("layer")]
    if len(base) < len(raw):
        layers = 1 + max(pos.get("layer", 0) for pos, *_ in raw)
        raw = _arrange_layers(raw, base, h, layer_side(geometry), per_row or layers)
    min_x = min(x for _, x, _, _ in raw)
    min_y = min(y for _, _, y, _ in raw)
    return [(pos, round((x - min_x) * scale), round((y - min_y) * scale), round(width * scale))
            for pos, x, y, width in raw]


# Клавіша-«Г» (shape: "iso_enter" у geometry.json, ISO Enter): верхній ряд — на всю ширину w,
# нижні ряди вужчі — зліва виріз на стільки u.
ISO_ENTER_NOTCH = 0.25


def cell_height(pos: dict, geometry: dict, scale: float = 1.0) -> int:
    """Висота клавіші в px: h позиції — у рядах (типово 1), з проміжками між рядами всередині."""
    rows = pos.get("h", 1)
    return round((rows * (geometry["key_height"] + GAP) - GAP) * scale)


def cell_notch(pos: dict, geometry: dict, scale: float = 1.0) -> tuple[int, int] | None:
    """(ширина, висота) вирізу в лівому нижньому куті клавіші непрямокутної форми (shape), px;
    None — звичайний прямокутник. Висота вирізу = усе нижче за перший ряд клавіші."""
    if pos.get("shape") != "iso_enter":
        return None
    notch_w = round(ISO_ENTER_NOTCH * (geometry["key_width"] + GAP) * scale)
    row_h = round(geometry["key_height"] * scale)
    return notch_w, cell_height(pos, geometry, scale) - row_h


def cell_rects(width: float, height: float, notch: tuple[int, int] | None) -> list[tuple]:
    """Клавіша як об'єднання прямокутників (x0, y0, x1, y1) від її лівого верхнього кута:
    звичайна — один, «Г» — верх на всю ширину + вужча колона на всю висоту. Рамка «Г» без шва
    всередині: спершу всі прямокутники кольором рамки, потім ті самі, звужені на її товщину, — заливкою
    (inset_rects)."""
    if not notch:
        return [(0, 0, width, height)]
    notch_w, notch_h = notch
    return [(0, 0, width, height - notch_h), (notch_w, 0, width, height)]


def inset_rects(rects: list[tuple], by: float) -> list[tuple]:
    return [(x0 + by, y0 + by, x1 - by, y1 - by) for x0, y0, x1, y1 in rects]


def text_center(width: float, height: float, notch: tuple[int, int] | None) -> tuple[float, float]:
    """Центр напису: посередині клавіші; у «Г» — посередині колони (щоб не налазив на виріз)."""
    left = notch[0] if notch else 0
    return (left + width) / 2, height / 2


from core.personal import is_filler  # noqa: E402


def without_thumbs(cells: list[tuple], geometry: dict) -> list[tuple]:
    """Клавіші для картинки — без службових клавіш великих пальців (автор, 2027-01-01). Лишаються ті,
    що тримають шар (однією рукою): без них не видно, як до шару дістатись."""
    holders = set((geometry.get("layer_keys") or {}).values())
    return [c for c in cells if c[0].get("role") != "mod" or c[0]["id"] in holders
            or not str(c[0].get("finger", "")).endswith("thumb")]


def cap_layers(width: int, height: int, finger, step: int = 0, style: str = KEY_STYLE) -> list[tuple]:
    """Ковпачок літерної клавіші в стилі скіна, як на дошці (uiux/keycap.py): [(x0, y0, x1, y1, радіус, колір)]
    від її верхнього лівого кута, знизу догори."""
    w, h, r = width, height, RADIUS
    face, bar = keycap.face_color(finger, style, step), theme.FINGER_BARS.get(finger, KEY_LINE)
    size = round(keycap.accent_size(style, step))
    if style == "bar":
        return [(0, 0, w, h, r, KEY_LINE), (1, 1, w - 1, h - 1, r, bar), (1, 1, w - 1, h - size, r, face),
                (1, h // 2, w - 1, h - size, 0, face)]
    if style == "led":
        return [(0, 0, w, h, r, blend("#000000", face, 0.35)), (0, 0, w, h - 3, r, face),
                (2, r // 2 + 3, 2 + size, h - 5 - r // 2, 1, bar)]
    if style == "ink":
        return [(size, size, w, h, r, theme.FINGER_COLORS.get(finger, KEY_LINE)), (0, 0, w - size, h - size, r, KEY_LINE),
                (2, 2, w - size - 2, h - size - 2, max(r - 2, 0), face)]
    if style == "relief":
        side = blend(bar, KEY_LINE, 0.3 * step) if step > 0 else KEY_LINE
        return [(0, 0, w, h, r, side), (0, 0, w, h - size, r, face)]
    return [(0, 0, w, h, r, face)]


def _cells(keys, geometry: dict, geometry_name: str, heat: dict | None = None) -> list[dict]:
    """Клавіші з координатами (від 0), підписом і кольором.
    heat — {position_id: {fill, ink, text}} (core.heat.cells): теплова мапа
    замість кольорів пальців; літера без даних — сіра."""
    by_position = {k.position_id: k for k in keys}
    labels = MOD_LABELS.get(geometry_name, {})
    # другий символ на клавіші: AltGr+літера (звичайна) і прив'язаний до позиції (Corne: ґ на CYR_S)
    from core.layout_codec import altgr_map
    altgr = altgr_map({k.position_id: k.char for k in keys}, geometry)
    holds = {pid: layer for layer, pid in (geometry.get("layer_keys") or {}).items()}   # однією рукою
    marks = finger_marks.marks(geometry)       # сила пальців: густіше / блідіше, вимкнений — штрих
    out = []
    shown = without_thumbs(key_cells(geometry, geometry_name), geometry)
    left, top = min(x for _, x, _, _ in shown), min(y for _, _, y, _ in shown)
    for pos, x, y, width in shown:
        x, y = x - left, y - top
        key = by_position.get(pos["id"])
        char = key.char if key is not None else pos.get("default", "")
        if is_filler(char):      # порожнє місце шару (однією рукою)
            char = ""
        is_mod = pos.get("role") == "mod" or not char
        finger = key.finger if key is not None else None
        color, ink, note, height = TEXT_DIM, KEY_TEXT, "", cell_height(pos, geometry)
        mark, cover, layers = marks.get(pos["id"], finger_marks.PLAIN), "", None
        if heat is None and not is_mod and finger is not None:
            if mark.cover is not None:
                color, ink, cover = OFF_FACE, OFF_TEXT, theme.FINGER_BARS[mark.cover]
            else:
                color = keycap.face_color(finger, KEY_STYLE, mark.step)
                ink = theme.FILL_TEXT if KEY_STYLE == "fill" else KEY_TEXT      # як на дошці
                layers = cap_layers(width, height, finger, mark.step)
        if heat is not None and not is_mod:
            cell = heat.get(pos["id"])
            color, ink, note = (cell["fill"], cell["ink"], cell["text"]) if cell else (SLOT, TEXT_DIM, "")
        out.append({
            "x": x, "y": y, "w": width, "h": height,
            "notch": cell_notch(pos, geometry),
            "label": labels.get(char, char) if is_mod else char,
            "mod": is_mod,
            "altgr": "" if is_mod else altgr.get(char, ""),
            "color": color, "ink": ink, "note": note, "cover": cover,
            "layers": layers or [(0, 0, width, height, RADIUS, color)],
            "lift": 0 if layers is None else round(keycap.lift(mark)),     # борт / смужка стилю під рискою F/J
            "homing": bool(pos.get("homing")),
            "layer_key": f"шар {holds[pos['id']] + 1}" if pos["id"] in holds else "",
        })
    return out


def _font(names, size):
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def default_title(geometry_name: str, score: float | None) -> tuple[str, str]:
    from config.main_config import GEOMETRY_TITLES
    title = GEOMETRY_TITLES.get(geometry_name, geometry_name)
    if score is not None:
        title += f" · штраф {score:.2f}"
    return title, datetime.now().strftime("%Y-%m-%d %H:%M")


def _png_shape(draw, x0, y0, cell: dict, s: int, fill: str, outline: str = "") -> None:
    """Клавіша (прямокутник або «Г», cell_rects) із заокругленими кутами; outline — рамка s px."""
    rects = [(x0 + a * s, y0 + b * s, x0 + c * s - 1, y0 + d * s - 1)
             for a, b, c, d in cell_rects(cell["w"], cell["h"], cell["notch"])]
    if outline:
        for box in rects:
            draw.rounded_rectangle(box, radius=3 * s, fill=outline)
        rects = inset_rects(rects, s)
    for box in rects:
        draw.rounded_rectangle(box, radius=3 * s if not outline else 2 * s, fill=fill)


def render_png(keys, geometry: dict, geometry_name: str, path, title: str = "", subtitle: str = "",
               scale: int = 2, heat: dict | None = None, footer: str = "") -> Path:
    cells = _cells(keys, geometry, geometry_name, heat)
    width = max(c["x"] + c["w"] for c in cells) + 2 * MARGIN
    board_bottom = max(c["y"] + c["h"] for c in cells) + TITLE_H + MARGIN
    height = board_bottom + MARGIN + (FOOTER_H if footer else 0)
    s = scale
    image = Image.new("RGB", (width * s, height * s), PANEL)
    draw = ImageDraw.Draw(image)
    title_font = _font(TEXT_FONTS, 17 * s)
    sub_font = _font(TEXT_FONTS, 13 * s)
    key_font = _font(TEXT_FONTS, 22 * s)
    symbol_font = _font(SYMBOL_FONTS, 20 * s)
    small_font = _font(TEXT_FONTS, 12 * s)
    small_symbol_font = _font(SYMBOL_FONTS, 12 * s)
    altgr_font = _font(TEXT_FONTS, 13 * s)
    note_font = _font(TEXT_FONTS, 10 * s)

    if title:
        draw.text((MARGIN * s, (MARGIN + 18) * s), title, font=title_font, fill=TEXT, anchor="ls")
    if subtitle:
        draw.text(((width - MARGIN) * s, (MARGIN + 18) * s), subtitle, font=sub_font, fill=TEXT_DIM, anchor="rs")

    for c in cells:
        x0, y0 = (MARGIN + c["x"]) * s, (MARGIN + TITLE_H + c["y"]) * s
        cx, cy = text_center(c["w"], c["h"], c["notch"])
        center = (x0 + cx * s, y0 + cy * s)
        if c["mod"]:
            _png_shape(draw, x0, y0, c, s, FROZEN_BG, FROZEN_FG)
            label = c["label"]
            if len(label) == 1:
                font = symbol_font
            else:  # «⇧ Shift», «Enter ⏎»: стрілки є лише в символьному шрифті
                font = small_font if label.isascii() else small_symbol_font
            draw.text(center, label, font=font, fill=FROZEN_FG, anchor="mm")
            if c["layer_key"]:  # однією рукою: ця клавіша тримає шар — дрібно в лівому верхньому куті
                draw.text((x0 + 5 * s, y0 + 3 * s), c["layer_key"], font=altgr_font, fill=FROZEN_FG, anchor="la")
        else:
            for a, b, x1, y1, r, fill in c["layers"]:
                draw.rounded_rectangle((x0 + a * s, y0 + b * s, x0 + x1 * s - 1, y0 + y1 * s - 1),
                                       radius=r * s, fill=fill)
            if c["cover"]:  # клавіша вимкненого пальця: штрих і крапка пальця, що її бере
                x1, y1 = x0 + c["w"] * s - 1, y0 + c["h"] * s - 1
                smooth.paste_hatch(image, (x0, y0, x1, y1), RADIUS * s, OFF_STRIPE,
                                   finger_marks.HATCH_STEP * s, finger_marks.HATCH_WIDTH * s)
                d = finger_marks.DOT * s
                draw.ellipse((x1 - 4 * s - d, y1 - 4 * s - d, x1 - 4 * s, y1 - 4 * s), fill=c["cover"])
            draw.text(center, c["label"], font=key_font, fill=c["ink"], anchor="mm")
            if c["altgr"]:  # AltGr-символ — дрібно в правому верхньому куті
                draw.text((x0 + (c["w"] - ALTGR_INSET) * s, y0 + 3 * s), c["altgr"], font=altgr_font,
                          fill=c["ink"], anchor="ra")
            if c["note"]:  # теплова мапа: відсоток — дрібно внизу
                draw.text((center[0], y0 + (c["h"] - 3) * s), c["note"], font=note_font,
                          fill=c["ink"], anchor="ms")
        if c["homing"]:  # риска під вказівний (F/J); з тепловою мапою — над відсотком
            bottom = y0 + (c["h"] - HOMING_BOTTOM - c["lift"] - (11 if c["note"] else 0)) * s
            half = HOMING_W * s / 2
            draw.rounded_rectangle((center[0] - half, bottom - HOMING_H * s, center[0] + half, bottom),
                                   radius=HOMING_H * s / 2, fill=FROZEN_FG if c["mod"] else c["ink"])
    if footer:
        for i, line in enumerate(footer.splitlines()[:2]):
            draw.text((MARGIN * s, (board_bottom + 22 + 20 * i) * s), line, font=sub_font, fill=TEXT_DIM,
                      anchor="ls")

    path = Path(path)
    image.save(path)
    return path


def _svg_shape(x, y, cell: dict, fill: str, outline: str = "") -> list[str]:
    """Клавіша (прямокутник або «Г», cell_rects) для SVG; outline — рамка 1 px, як у PNG."""
    rects = cell_rects(cell["w"], cell["h"], cell["notch"])
    out = []
    if outline:
        out += [f'<rect x="{x + a}" y="{y + b}" width="{c - a}" height="{d - b}" rx="3" fill="{outline}"/>'
                for a, b, c, d in rects]
        rects = inset_rects(rects, 1)
    out += [f'<rect x="{x + a}" y="{y + b}" width="{c - a}" height="{d - b}" rx="{2 if outline else 3}" '
            f'fill="{fill}"/>' for a, b, c, d in rects]
    return out


def render_svg(keys, geometry: dict, geometry_name: str, title: str = "", subtitle: str = "",
               heat: dict | None = None, footer: str = "") -> str:
    cells = _cells(keys, geometry, geometry_name, heat)
    width = max(c["x"] + c["w"] for c in cells) + 2 * MARGIN
    board_bottom = max(c["y"] + c["h"] for c in cells) + TITLE_H + MARGIN
    height = board_bottom + MARGIN + (FOOTER_H if footer else 0)
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
             f'viewBox="0 0 {width} {height}">',
             f'<rect width="100%" height="100%" fill="{PANEL}"/>']
    if any(c["cover"] for c in cells):   # штрих клавіш вимкненого пальця
        step = finger_marks.HATCH_STEP * 0.7071          # крок упоперек ліній, як у PNG
        parts.append(f'<defs><pattern id="off" width="{step:.2f}" height="{step:.2f}" patternUnits="userSpaceOnUse" '
                     f'patternTransform="rotate(45)"><rect width="{finger_marks.HATCH_WIDTH}" height="{step:.2f}" '
                     f'fill="{OFF_STRIPE}"/></pattern></defs>')
    if title:
        parts.append(f'<text x="{MARGIN}" y="{MARGIN + 18}" font-family="{SVG_FONT}" font-size="17" '
                     f'fill="{TEXT}">{escape(title)}</text>')
    if subtitle:
        parts.append(f'<text x="{width - MARGIN}" y="{MARGIN + 18}" font-family="{SVG_FONT}" font-size="13" '
                     f'text-anchor="end" fill="{TEXT_DIM}">{escape(subtitle)}</text>')
    for c in cells:
        x, y = MARGIN + c["x"], MARGIN + TITLE_H + c["y"]
        cx, cy = text_center(c["w"], c["h"], c["notch"])
        cx, cy = x + cx, y + cy
        if c["mod"]:
            parts += _svg_shape(x, y, c, FROZEN_BG, FROZEN_FG)
            size = 20 if len(c["label"]) == 1 else 12
            fill = FROZEN_FG
            if c["layer_key"]:
                parts.append(f'<text x="{x + 5}" y="{y + 12}" font-family="{SVG_FONT}" font-weight="bold" '
                             f'font-size="10" fill="{FROZEN_FG}">{escape(c["layer_key"])}</text>')
        else:
            parts += [f'<rect x="{x + a}" y="{y + b}" width="{x1 - a}" height="{y1 - b}" rx="{r}" fill="{fill}"/>'
                      for a, b, x1, y1, r, fill in c["layers"]]
            if c["cover"]:
                half = finger_marks.DOT / 2
                parts.append(f'<rect x="{x}" y="{y}" width="{c["w"]}" height="{c["h"]}" rx="{RADIUS}" fill="url(#off)"/>'
                             f'<circle cx="{x + c["w"] - 4 - half}" cy="{y + c["h"] - 4 - half}" r="{half}" '
                             f'fill="{c["cover"]}"/>')
            size, fill = 22, c["ink"]
        parts.append(f'<text x="{cx}" y="{cy}" font-family="{SVG_FONT}" font-weight="bold" font-size="{size}" '
                     f'text-anchor="middle" dominant-baseline="central" fill="{fill}">{escape(c["label"])}</text>')
        if c["altgr"]:
            parts.append(f'<text x="{x + c["w"] - ALTGR_INSET}" y="{y + 3}" font-family="{SVG_FONT}" font-weight="bold" '
                         f'font-size="13" text-anchor="end" dominant-baseline="hanging" fill="{c["ink"]}">'
                         f'{escape(c["altgr"])}</text>')
        if c["note"]:
            parts.append(f'<text x="{cx}" y="{y + c["h"] - 3}" font-family="{SVG_FONT}" font-size="10" '
                         f'text-anchor="middle" fill="{c["ink"]}">{escape(c["note"])}</text>')
        if c["homing"]:
            bottom = y + c["h"] - HOMING_BOTTOM - c["lift"] - (11 if c["note"] else 0)
            parts.append(f'<rect x="{cx - HOMING_W / 2}" y="{bottom - HOMING_H}" width="{HOMING_W}" '
                         f'height="{HOMING_H}" rx="{HOMING_H / 2}" fill="{FROZEN_FG if c["mod"] else c["ink"]}"/>')
    if footer:
        for i, line in enumerate(footer.splitlines()[:2]):
            parts.append(f'<text x="{MARGIN}" y="{board_bottom + 22 + 20 * i}" font-family="{SVG_FONT}" '
                         f'font-size="13" fill="{TEXT_DIM}">{escape(line)}</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def save(keys, geometry: dict, geometry_name: str, path, title: str = "", subtitle: str = "",
         heat: dict | None = None, footer: str = "") -> Path:
    """PNG або SVG — за розширенням. heat/footer — теплова мапа і рядок під дошкою."""
    path = Path(path)
    if path.suffix.lower() == ".svg":
        path.write_text(render_svg(keys, geometry, geometry_name, title, subtitle, heat, footer),
                        encoding="utf-8")
        return path
    return render_png(keys, geometry, geometry_name, path, title, subtitle, heat=heat, footer=footer)


def main(argv=None):
    from config.main_config import ACTIVE, GEOMETRIES, STATISTIC, geometry_config, load_moves
    from core.layout_factory import build_layout
    from core.scorer import MovementScoringEngine

    parser = argparse.ArgumentParser(description="Картинка розкладки (PNG/SVG)")
    parser.add_argument("layout", help="розкладка у форматі Rec>> або '-' (типова для геометрії)")
    parser.add_argument("out", help="OUT.png або OUT.svg")
    parser.add_argument("--geometry", choices=sorted(GEOMETRIES), default=ACTIVE)
    parser.add_argument("--title", help="заголовок (типово: режим і штраф)")
    parser.add_argument("--subtitle", help="праворуч дрібно (типово: дата)")
    args = parser.parse_args(argv)

    geometry = geometry_config(args.geometry)
    if args.layout != "-":
        from core import altgr
        geometry = altgr.with_side(geometry, altgr.side_from_file(args.layout) or altgr.DEFAULT_SIDE)
    layout = build_layout(geometry)
    if args.layout != "-":
        chars = {d["position_id"]: d["char"] for d in json.loads(Path(args.layout).read_text(encoding="utf-8"))}
        for key in layout.keys:
            if key.position_id in chars:
                key.char = chars[key.position_id]
    title, subtitle = args.title, args.subtitle
    if title is None or subtitle is None:
        engine = MovementScoringEngine(layout.keys, load_moves(args.geometry)).prepare_statistics(STATISTIC)
        auto_title, auto_subtitle = default_title(args.geometry, engine.score().total_penalty / 1e8)
        title = auto_title if title is None else title
        subtitle = auto_subtitle if subtitle is None else subtitle
    print(save(layout.keys, geometry, args.geometry, args.out, title, subtitle))


if __name__ == "__main__":
    sys.exit(main())
