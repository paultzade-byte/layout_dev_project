"""AltGr: з якого боку клавіша (правий AltGr / лівий Alt як AltGr) і символи на ній. Без Tk.

Клавіша AltGr на дошці одна (та сама позиція, `altgr_side: right` у geometry.json); ліворуч у неї лише
інше місце й палець — з `one_hand_positions` (лівий Alt). id не міняється, тож файли розкладки сумісні
зі старими версіями; сторона — поле "altgr_side" у записі цієї клавіші. Однією рукою клавіші AltGr
вибирає core/personal.py; якщо AltGr там тримає шар, символ стає на місце цього шару (put_on_layer).
"""

from __future__ import annotations

import json
import unicodedata

from core import layout_codec, personal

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


def symbols_from_data(data) -> dict[str, str] | None:
    """AltGr-символи з файлу розкладки ({літера: символ}, поле "altgr"); None — файл їх не каже (старий)."""
    entries = [d for d in data if isinstance(d, dict) and "altgr" in d] if isinstance(data, list) else []
    if not entries:
        return None
    return {d["char"]: d["altgr"] for d in entries if isinstance(d["altgr"], str) and len(d["altgr"]) == 1
            and d["altgr"].strip() and isinstance(d.get("char"), str) and len(d["char"]) == 1}


def symbols_by_key(chars: dict[int, str], geometry: dict) -> dict[str, str]:
    """Однією рукою, AltGr вільний: {фізична клавіша: AltGr-символ}. Символ літери верхнього шару — на AltGr +
    її клавіша (клавішу шару тримати не треба), якщо там нема символу літери основного шару. Дві різні
    позначки на одній клавіші, і другої на дошці більше ніде нема — ValueError, щоб символ не зник мовчки."""
    symbols = geometry.get("altgr") or {}
    key_of = {p["id"]: p.get("key") for p in geometry["positions"]}
    slots = sorted((p for p in geometry["positions"] if chars.get(p["id"]) in symbols),
                   key=lambda p: p.get("layer", 0))
    out, owner, clash = {}, {}, []
    for pos in slots:
        letter = chars[pos["id"]]
        key, symbol = key_of.get(pos.get("base", pos["id"])), symbols[letter]
        if not key:
            continue
        if key in out and out[key] != symbol:
            clash.append((letter, symbol, owner[key]))
        else:
            out[key], owner[key] = symbol, letter
    present = set(chars.values()) | set(out.values())
    for letter, symbol, other in clash:
        if symbol not in present:
            raise ValueError(f"AltGr+«{letter}» = «{symbol}» і AltGr+«{other}» — на одній клавіші. "
                             f"Перетягни символ «{symbol}» на іншу літеру основного шару.")
    return out


def side_from_file(path) -> str | None:
    try:
        with open(path, encoding="utf-8") as file:
            return side_from_data(json.load(file))
    except (OSError, ValueError):
        return None


def clean_symbol(text: str) -> str:
    """Вписане людиною -> символ; порожньо -> "". Непридатне — ValueError з поясненням."""
    symbol = unicodedata.normalize("NFC", text.strip())
    symbol = symbol.lower() if len(symbol.lower()) == 1 else symbol    # велику дає Shift+AltGr
    if symbol and (not layout_codec.is_symbol(symbol) or ord(symbol) > 0xFFFF):   # .klc знає лише 4 hex-цифри
        raise ValueError("На AltGr можна поставити рівно один видимий символ.")
    return symbol


def put_on_layer(layout, position_id: int, text: str, required) -> bool:
    """Однією рукою, коли AltGr тримає шар: символ text — на місце position_id цього шару (порожньо —
    прибрати). Символ, що вже є на іншому шарі з утриманням, міняється з цим місцем. required — літери,
    без яких розкладка неповна. False — нічого не змінилось; не можна — ValueError з поясненням."""
    key = next(k for k in layout.keys if k.position_id == position_id)
    symbol = clean_symbol(text)
    if key.char in required:
        raise ValueError(f"«{key.char}» — літера розкладки: її можна лише перетягнути.")
    if symbol == key.char or not symbol and personal.is_filler(key.char):
        return False
    other = next((k for k in layout.keys if symbol and k.char == symbol), None)
    if other is None:
        key.char = symbol
        personal.fill_empty(layout)              # прибрали — місце знову вільне
        return True
    if other.is_frozen:
        raise ValueError(f"«{symbol}» заморожена — спершу розморозь (права кнопка).")
    if not other.layer:
        raise ValueError(f"«{symbol}» — на основному шарі, там порожніх клавіш бути не може. "
                         "Перетягни її на літеру шару AltGr — поміняються.")
    key.char, other.char = other.char, key.char
    return True


def with_symbol(symbols: dict[str, str], letter: str, text: str) -> dict[str, str]:
    """{літера: AltGr-символ} після «на AltGr+letter поставити text» (порожньо — прибрати). Символ, що
    вже був на іншій літері, переїжджає звідти. Непридатний текст — ValueError з поясненням."""
    out = {k: v for k, v in symbols.items() if k != letter}
    symbol = clean_symbol(text)
    if not symbol:
        return out
    if symbol == letter:
        raise ValueError(f"«{letter}» і так на цій клавіші, без AltGr.")
    out = {k: v for k, v in out.items() if v != symbol}
    if len(out) >= layout_codec.MAX_ALTGR:
        raise ValueError(f"На AltGr уже {len(out)} символів — більше не можна. Спершу прибери якийсь.")
    out[letter] = symbol
    return out
