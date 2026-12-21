"""AltGr обома руками: з якого боку клавіша (правий AltGr / лівий Alt як AltGr) і символи на ній. Без Tk.

Клавіша AltGr на дошці одна (та сама позиція, `altgr_side: right` у geometry.json); ліворуч у неї лише
інше місце й палець — з `one_hand_positions` (лівий Alt). id не міняється, тож файли розкладки сумісні
зі старими версіями; сторона — поле "altgr_side" у записі цієї клавіші. Однією рукою клавіші AltGr
вибирає core/personal.py.
"""

from __future__ import annotations

import json
import unicodedata

from core import layout_codec

SIDES = ("left", "right")
DEFAULT_SIDE = "right"
SIDE_TITLES = {"left": "AltGr зліва (лівий Alt)", "right": "AltGr справа"}
_KEEP = ("id", "default")          # решта полів позиції — від клавіші з іншого боку


def key_id(geometry: dict) -> int | None:
    """id клавіші AltGr на дошці; None — у геометрії її нема (Corne, Dactyl)."""
    return next((p["id"] for p in geometry["positions"] if p.get("altgr_side") in SIDES), None)


def side_of(geometry: dict) -> str:
    """З якого боку AltGr у геометрії; клавіші нема — типовий."""
    pid = key_id(geometry)
    return next((p["altgr_side"] for p in geometry["positions"] if p["id"] == pid), DEFAULT_SIDE)


def with_side(geometry: dict, side: str) -> dict:
    """Геометрія з AltGr на боці side (копія; вхідна — базова з geometry.json — не змінюється)."""
    place = next((p for p in geometry.get("one_hand_positions", []) if p.get("altgr_side") == side), None)
    pid = key_id(geometry)
    if place is None or pid is None or side_of(geometry) == side:
        return geometry
    moved = [{**{k: v for k, v in place.items() if k not in _KEEP}, **{k: p[k] for k in _KEEP}}
             if p["id"] == pid else p for p in geometry["positions"]]
    return {**geometry, "positions": moved}


def side_from_data(data) -> str | None:
    """Сторона з файлу розкладки; None — файл її не каже (старий / бите поле)."""
    if not isinstance(data, list):
        return None
    return next((d["altgr_side"] for d in data if isinstance(d, dict) and d.get("altgr_side") in SIDES), None)


def side_from_file(path) -> str | None:
    try:
        with open(path, encoding="utf-8") as file:
            return side_from_data(json.load(file))
    except (OSError, ValueError):
        return None


def with_symbol(symbols: dict[str, str], letter: str, text: str) -> dict[str, str]:
    """{літера: AltGr-символ} після «на AltGr+letter поставити text» (порожньо — прибрати). Символ, що
    вже був на іншій літері, переїжджає звідти. Непридатний текст — ValueError з поясненням."""
    out = {k: v for k, v in symbols.items() if k != letter}
    symbol = unicodedata.normalize("NFC", text.strip())
    if not symbol:
        return out
    symbol = symbol.lower() if len(symbol.lower()) == 1 else symbol    # велику дає Shift+AltGr
    if not layout_codec.is_symbol(symbol) or ord(symbol) > 0xFFFF:     # .klc знає лише 4 hex-цифри
        raise ValueError("На AltGr можна поставити рівно один видимий символ.")
    if symbol == letter:
        raise ValueError(f"«{letter}» і так на цій клавіші, без AltGr.")
    out = {k: v for k, v in out.items() if v != symbol}
    if len(out) >= layout_codec.MAX_ALTGR:
        raise ValueError(f"На AltGr уже {len(out)} символів — більше не можна. Спершу прибери якийсь.")
    out[letter] = symbol
    return out
