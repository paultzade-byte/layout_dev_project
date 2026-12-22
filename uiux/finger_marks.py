"""Сила пальців кольором (вікно «Пальці», макет — полотно редизайну, «Вікно Пальці»). Без Tk.

Сильніший за звичайного палець — густіша заливка клавіші, слабший — блідіша; клавіша вимкненого —
штрихована, з крапкою кольору пальця, що її тепер бере. Міряємо від звичайної сили цього пальця
(personal.DEFAULT_STRENGTH): зі «Звичайними» дошка виглядає, як завжди.

Малюють: uiux/keycap.py (дошка, схема тренажера), uiux/render.py («Скрін»).
"""

from __future__ import annotations

import colorsys
from typing import NamedTuple

from core import personal
from core.models import Finger
from uiux.theme import blend, contrast

MIN_CONTRAST = 4.5                             # літера на клавіші читається за будь-якої сили
STRONG = {1: 0.28, 2: 0.46, 3: 0.64}           # частка густого кольору: на скільки сильніший
WEAK = {1: 0.20, 2: 0.33, 3: 0.46}             # частка блідого: на скільки слабший
HATCH_STEP, HATCH_WIDTH, DOT = 9, 3, 7         # штрих вимкненого: крок, товщина; діаметр крапки (px)


class Mark(NamedTuple):
    step: int = 0                              # сила мінус звичайна цього пальця: -3..3
    cover: Finger | None = None                # клавіша вимкненого пальця: хто її бере


PLAIN = Mark()


def marks(geometry: dict) -> dict[int, Mark]:
    """{id позиції: Mark} — лише клавіші, що виглядають інакше, ніж зі звичайними пальцями."""
    levels = geometry.get("finger_levels") or {}
    if not levels:
        return {}
    out = {}
    for position in geometry["positions"]:
        if position.get("role") == "mod":
            continue
        hand, name = position["finger"].split("_", 1)
        if position.get("covers"):
            out[position["id"]] = Mark(cover=Finger[name.upper()])
            continue
        level = levels.get(f"{'left' if hand == 'L' else 'right'}.{name}")
        if level:
            out[position["id"]] = Mark(step=level - personal.DEFAULT_STRENGTH[name])
    return out


def vivid(color: str) -> str:
    """Густий варіант кольору — для заливки кольором пальця («Ностальгія»), де темнішого в скіні нема."""
    r, g, b = (int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    h, light, s = colorsys.rgb_to_hls(r, g, b)
    rgb = colorsys.hls_to_rgb(h, max(0.0, light - 0.16), min(1.0, s + 0.35))
    return "#" + "".join(f"{round(v * 255):02x}" for v in rgb)


def shade(color: str, step: int, deep: str, pale: str, ink: str) -> str:
    """Заливка color для сили step: до deep (сильний) або pale (слабкий) — настільки, щоб текст ink читався."""
    if not step:
        return color
    target, share = (deep, STRONG[min(step, 3)]) if step > 0 else (pale, WEAK[min(-step, 3)])
    floor = min(MIN_CONTRAST, contrast(ink, color))
    while share > 0.01:
        mixed = blend(target, color, share)
        if contrast(ink, mixed) >= floor:
            return mixed
        share -= 0.04
    return color
