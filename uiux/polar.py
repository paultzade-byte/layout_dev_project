"""Полярний графік осей оціночника (core/evaluator.py) на tk.Canvas: фігури — PIL (згладжено), підписи — Tk.

    draw(canvas, axes, series)      # series — [Series(...)]; радіус = бал 0..100

Площа фігури нічого не означає (залежить від порядку осей), тому заливка ледь помітна. Розкладки
відрізняються кольором, штрихом лінії і формою точки — не лише кольором. Кольори — з теми скіна.
"""

from __future__ import annotations

import math
import tkinter as tk
from dataclasses import dataclass

from PIL import Image, ImageColor, ImageDraw, ImageTk

from uiux import theme
from uiux.theme import ACCENT, FONT, PANEL, SLOT, TEXT, TEXT_DIM, px

SS = 4                                   # малюємо в стільки разів більше, потім зменшуємо
DASHES = ((), (9, 5), (3, 4), (12, 4, 3, 4))       # суцільна — дошка, далі — вибрані
MARKERS = ("circle", "square", "triangle", "diamond")
LABEL_GAP = 12


@dataclass(frozen=True)
class Series:
    name: str
    scores: dict          # {id осі: 0..100}
    slot: int             # 0 — дошка, 1..3 — вибрані розкладки: колір, штрих, форма точки


def _distance(a: str, b: str) -> float:
    (r1, g1, b1), (r2, g2, b2) = ImageColor.getrgb(a), ImageColor.getrgb(b)
    return math.sqrt(2 * (r1 - r2) ** 2 + 4 * (g1 - g2) ** 2 + 3 * (b1 - b2) ** 2)


def pick_colors(count: int = 3) -> tuple[str, ...]:
    """ACCENT + кольори скіна, видимі на PANEL і якнайдальші один від одного (у «Тінті» групи надто бліді)."""
    pool = [c for c in (*theme.GROUP_COLORS.values(), *theme.FINGER_BARS.values(), TEXT)
            if theme.contrast(c, PANEL) >= 1.8]
    chosen = [ACCENT]
    while len(chosen) <= count:
        chosen.append(max(pool, key=lambda c: min(_distance(c, d) for d in chosen)))
    return tuple(chosen)


COLORS = pick_colors()


def _line(d: ImageDraw.ImageDraw, points, color, width, dash) -> None:
    """Ламана зі штрихом (довжини dash — у пікселях картинки), неперервним через вершини."""
    if not dash:
        d.line(points, fill=color, width=width, joint="curve")
        return
    left, i = dash[0], 0
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        length = math.hypot(x2 - x1, y2 - y1)
        at = 0.0
        while length - at > 1e-6:
            step = min(left, length - at)
            if i % 2 == 0:
                a, b = at / length, (at + step) / length
                d.line([(x1 + (x2 - x1) * a, y1 + (y2 - y1) * a), (x1 + (x2 - x1) * b, y1 + (y2 - y1) * b)],
                       fill=color, width=width)
            at, left = at + step, left - step
            if left <= 1e-6:
                i = (i + 1) % len(dash)
                left = dash[i]


def _marker(d: ImageDraw.ImageDraw, x, y, r, shape, color) -> None:
    for size, fill in ((r * 1.45, PANEL), (r, color)):       # обідок кольору дошки, щоб точки не зливались
        if shape == "circle":
            d.ellipse([x - size, y - size, x + size, y + size], fill=fill)
            continue
        corners = {"square": (45, 4, 1.2), "triangle": (-90, 3, 1.35), "diamond": (0, 4, 1.35)}[shape]
        start, n, k = corners
        d.polygon([(x + size * k * math.cos(math.radians(start + 360 * j / n)),
                    y + size * k * math.sin(math.radians(start + 360 * j / n))) for j in range(n)], fill=fill)


def _point(cx, cy, r, i, n):
    a = -math.pi / 2 + 2 * math.pi * i / n
    return cx + r * math.cos(a), cy + r * math.sin(a)


def render(size: int, radius: int, axes, series) -> Image.Image:
    """Квадратна картинка size×size: кільця 25/50/75/100, спиці, фігури."""
    s, c, n = size * SS, size * SS / 2, len(axes)
    img = Image.new("RGB", (s, s), PANEL)
    d = ImageDraw.Draw(img)
    big = radius * SS
    grid = theme.blend(TEXT_DIM, PANEL, 0.35)
    for part in (0.25, 0.5, 0.75, 1):
        r = big * part
        d.ellipse([c - r, c - r, c + r, c + r], outline=grid, width=SS)
    for i in range(n):
        d.line([(c, c), _point(c, c, big, i, n)], fill=grid, width=SS)
    shapes = [(one, [_point(c, c, big * one.scores[a.id] / 100, i, n) for i, a in enumerate(axes)])
              for one in series]
    for one, points in shapes:
        veil = Image.new("L", (s, s), 0)
        ImageDraw.Draw(veil).polygon(points, fill=24)
        img.paste(Image.new("RGB", (s, s), COLORS[one.slot]), mask=veil)
    d = ImageDraw.Draw(img)
    for one, points in reversed(shapes):                     # дошка (перша) — зверху
        _line(d, [*points, points[0]], COLORS[one.slot], px(2) * SS, [v * SS * px(1) for v in DASHES[one.slot]])
        for x, y in points:
            _marker(d, x, y, px(4) * SS, MARKERS[one.slot], COLORS[one.slot])
    return img.resize((size, size), Image.LANCZOS)


def swatch(canvas: tk.Canvas, slot: int, width: int, height: int) -> None:
    """Зразок лінії розкладки (список, шапка таблиці)."""
    bg = canvas.cget("bg")
    img = Image.new("RGB", (width * SS, height * SS), bg)
    d = ImageDraw.Draw(img)
    y = height * SS / 2
    _line(d, [(0, y), (width * SS, y)], COLORS[slot], px(2) * SS, [v * SS * px(1) for v in DASHES[slot]])
    _marker(d, width * SS / 2, y, px(4) * SS, MARKERS[slot], COLORS[slot])
    canvas.image = ImageTk.PhotoImage(img.resize((width, height), Image.LANCZOS), master=canvas)
    canvas.delete("all")
    canvas.create_image(0, 0, image=canvas.image, anchor="nw")


def two_lines(title: str) -> str:
    words = title.split()
    if len(title) < 13 or len(words) < 2:
        return title
    cut = min(range(1, len(words)), key=lambda i: abs(len(" ".join(words[:i])) - len(" ".join(words[i:]))))
    return " ".join(words[:cut]) + "\n" + " ".join(words[cut:])


def draw(canvas: tk.Canvas, axes, series, width: int, height: int, radius: int) -> None:
    canvas.delete("all")
    size = 2 * (radius + px(8))
    cx, cy, n = width / 2, height / 2, len(axes)
    canvas.image = ImageTk.PhotoImage(render(size, radius, axes, series), master=canvas)   # посилання — інакше GC
    canvas.create_image(cx, cy, image=canvas.image)
    for i, axis in enumerate(axes):
        x, y = _point(cx, cy, radius + px(LABEL_GAP), i, n)
        dx, dy = (x - cx) / radius, (y - cy) / radius
        side = "" if abs(dx) < 0.15 else "w" if dx > 0 else "e"
        up = "s" if dy < -0.85 else "n" if dy > 0.85 else ""
        canvas.create_text(x, y, text=two_lines(axis.title), anchor=(up + side) or "center", fill=TEXT,
                           justify="center" if not side else "left" if side == "w" else "right",
                           font=(FONT, 10), tags="axis")
    for value in (50, 100):                                  # підписи кілець — між першими осями
        x, y = _point(cx, cy, radius * value / 100, 0.5, n)
        canvas.create_text(x, y, text=str(value), fill=TEXT_DIM, font=(FONT, 8), anchor="s", tags="ring")
