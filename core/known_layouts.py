"""Готові українські розкладки (config/ukrainian_layouts.json) і читання файлів розкладок для оцінки. Без Tk.

Описані для ANSI або Corne ("keyboard"). ISO має ті самі id клавіш, що ANSI (плюс LSGT, де лишається типовий
символ), Dactyl — ті самі літерні id, що Corne, тож підходять і туди (same_ids_as у geometry.json).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from config.main_config import GEOMETRIES as KEYBOARDS
from config.paths import CONFIG_DIR
from core.layout_factory import build_layout
from core.models import Layout

PATH = CONFIG_DIR / "ukrainian_layouts.json"
GEOMETRIES = ("generic_105_alpha", "generic_105_iso")
YCUKEN = "ЙЦУКЕН"
# id клавіш за рядами опису: верхній, домашній, нижній, `
ROW_IDS = ((0, 1, 2, 3, 4, 16, 17, 18, 19, 20, 32, 34, 35), (5, 6, 7, 8, 9, 21, 22, 23, 24, 25, 33),
           (11, 12, 13, 14, 15, 26, 27, 28, 29, 30), (38,))
EMPTY = "_"
CORNE = "corne_42"
CORNE_ROW_IDS = ((0, 1, 2, 3, 4, 16, 17, 18, 19, 20), (5, 6, 7, 8, 9, 10, 21, 22, 23, 24, 25, 31),
                 (38, 11, 12, 13, 14, 15, 26, 27, 28, 29, 30, 39))
ALTGR_ID = 1000      # {id: літера} у файлі: id клавіші + 1000 — та сама клавіша з AltGr
OTHER_KEYBOARD = "це розкладка для іншої клавіатури"
# рядки Monkeytype ansi -> наші ряди; з цифрового ряду — лише перша клавіша `
MONKEYTYPE_ROWS = ("row2", "row3", "row4", "row1")


class LayoutFileError(ValueError):
    """Файл не читається як розкладка цієї клавіатури."""


@dataclass(frozen=True)
class KnownLayout:
    name: str
    chars: dict = field(hash=False)      # {id: символ} — справжній базовий шар
    altgr: dict = field(hash=False)      # {літера на клавіші: символ на AltGr}
    spare: dict = field(hash=False)      # {літера лише з AltGr: порожня клавіша, де вона ще й на дошці}
    keyboard: str = GEOMETRIES[0]

    @property
    def altgr_by_id(self) -> dict[int, str]:
        where = {c: i for i, c in self.chars.items()}
        return {where[base]: symbol for base, symbol in self.altgr.items()}

    def board_chars(self) -> dict[int, str]:
        return {**self.chars, **{pid: letter for letter, pid in self.spare.items()}}

    def board_altgr(self, default: dict[str, str]) -> dict[str, str]:
        """Свої AltGr-символи + типові режиму, яких у розкладки нема. Апостроф мусить бути десь: якщо його
        типова літера зайнята, — на першій вільній домашнього ряду."""
        own = dict(self.altgr)
        for base, symbol in default.items():
            if symbol in own.values():
                continue
            if base in own:
                base = next(self.chars[i] for i in ROW_IDS[1] if self.chars.get(i, "") not in ("", *own))
            own[base] = symbol
        return own


@lru_cache(maxsize=1)
def known_layouts() -> tuple[KnownLayout, ...]:
    data = json.loads(PATH.read_text(encoding="utf-8"))
    out = []
    for item in data["layouts"]:
        keyboard = item.get("keyboard", GEOMETRIES[0])
        chars = {pid: ch for ids, row in zip(CORNE_ROW_IDS if keyboard == CORNE else ROW_IDS, item["rows"], strict=True)
                 for pid, ch in zip(ids, row, strict=True) if ch != EMPTY}
        out.append(KnownLayout(item["name"], chars, item["altgr"], item["spare"], keyboard))
    return tuple(out)


def for_geometry(geometry_name: str) -> tuple[KnownLayout, ...]:
    fits = {geometry_name, KEYBOARDS[geometry_name].get("same_ids_as")}
    return tuple(k for k in known_layouts() if k.keyboard in fits)


def board_layout(known: KnownLayout, geometry: dict) -> Layout:
    """Розкладка для дошки: ті самі символи, що й у режимі, лише на інших клавішах."""
    layout, chars = build_layout(geometry), known.board_chars()
    for key in layout.keys:
        key.char = chars.get(key.position_id, key.char)
    return layout


def match_board(chars: dict[int, str], geometry_name: str) -> KnownLayout | None:
    """Готова розкладка, що зараз на дошці (дошка ergoLAY має зайві копії літер — оцінюємо справжню)."""
    return next((k for k in for_geometry(geometry_name)
                 if all(chars.get(i) == c for i, c in k.board_chars().items())), None)


# --- файли розкладок для оцінки: ({id клавіші: символ}, {id клавіші: символ на AltGr})
def default_chars(geometry: dict) -> dict[int, str]:
    return {p["id"]: p.get("default", "") for p in geometry["positions"]}


def _monkeytype_chars(data: dict, geometry_name: str) -> tuple[dict, dict]:
    if data.get("type") != "ansi" or geometry_name not in GEOMETRIES:
        raise LayoutFileError("розкладку Monkeytype можна оцінити лише як ANSI на звичайній клавіатурі")
    chars, altgr = {}, {}
    for ids, row in zip(ROW_IDS, MONKEYTYPE_ROWS):
        for pid, key in zip(ids, data["keys"][row]):
            chars[pid] = key[0]
            if len(key) > 2:
                altgr[pid] = key[2]
    return chars, altgr


def _other_keyboard(ids: set[int], geometry: dict, geometry_name: str) -> bool:
    """id клавіш частково збігаються (Corne — підмножина ANSI), тому дивимось, чи це рівно набір іншої клавіатури.
    same_ids_as — чиї файли підходять і сюди (ISO <- ANSI, Dactyl <- Corne)."""
    allowed = {geometry_name, geometry.get("same_ids_as")}
    return any(ids == {p["id"] for p in keyboard.get("positions", [])}
               for name, keyboard in KEYBOARDS.items() if name not in allowed)


def read_layout(path, geometry: dict, geometry_name: str) -> tuple[dict[int, str], dict[int, str]]:
    """Файл програми, {id: літера} (id + 1000 — на AltGr) або Monkeytype. LayoutFileError — не підходить."""
    try:
        data = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
        if isinstance(data, dict) and "keys" in data:
            return _monkeytype_chars(data, geometry_name)
        if isinstance(data, dict) and data and all(k.isdigit() and isinstance(v, str) for k, v in data.items()):
            ids = {int(k): v for k, v in data.items()}
            chars = {i: c for i, c in ids.items() if i < ALTGR_ID}
            altgr = {i - ALTGR_ID: c for i, c in ids.items() if i >= ALTGR_ID}
        elif isinstance(data, list):
            if any(d.get("layer") for d in data):
                raise LayoutFileError("розкладка для однієї руки (з шарами) не порівнюється")
            chars = {d["position_id"]: d["char"] for d in data}
            if _other_keyboard(set(chars), geometry, geometry_name):
                raise LayoutFileError(OTHER_KEYBOARD)
            altgr = {d["position_id"]: d["altgr"] for d in data if isinstance(d.get("altgr"), str)}
        else:
            raise LayoutFileError("невідомий формат файлу")
    except LayoutFileError:
        raise
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError) as error:
        raise LayoutFileError(f"файл не читається як розкладка: {error}") from error
    if set(chars) - {p["id"] for p in geometry["positions"]}:
        raise LayoutFileError(OTHER_KEYBOARD)
    return chars, altgr
