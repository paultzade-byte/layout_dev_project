"""Мініатюра розкладки для «Порівняння»: лише літерні клавіші, без кольорів пальців (або теплова мапа). Сітка — render.key_cells."""

from __future__ import annotations

import tkinter as tk

from uiux import render
from uiux.theme import ACCENT, BUTTON, BUTTON_TEXT, FONT, SLOT, px

FULL_KEY = 50      # key_width у geometry.json, до масштабу
GROW = 5           # клавіші мініатюри ширші за справжні на стільки (проміжки вужчі — літери більші)
HALVES_GAP = 28    # спліт: проміжок між половинами (на справжній дошці — у рази більший)


def draw(canvas: tk.Canvas, geometry: dict, geometry_name: str, chars: dict[int, str], altgr: dict[int, str],
         width: int, heat: dict[int, dict] | None = None) -> None:
    """heat — {id клавіші: {fill, ink, text}} (core.heat.cells). Дошка на всю ширину width; висота canvas — під неї. altgr — {id клавіші: літера, що є лише на AltGr}."""
    canvas.delete("all")
    if geometry["stages"] == 0:
        columns = 1 + max(p["col"] for p in geometry["positions"] if p["hand"] == "L" and p.get("role") != "mod")
        first = min(p["col"] for p in geometry["positions"] if p["hand"] == "R" and p.get("role") != "mod")
        geometry = {**geometry, "split_gap": (columns - first) * (geometry["key_width"] + render.GAP) + HALVES_GAP}
    cells = [(pos, x, y, w + GROW) for pos, x, y, w in render.key_cells(geometry, geometry_name)
             if pos.get("role") != "mod" and pos.get("default")]
    left, top = min(x for _, x, _, _ in cells), min(y for _, _, y, _ in cells)
    scale = (width - 2) / (max(x + w for _, x, _, w in cells) - left)
    key_h = (geometry["key_height"] + GROW) * scale
    size = -max(7, round(FULL_KEY * scale * 0.7))            # від'ємний — у пікселях, не в пунктах
    small = -max(6, round(FULL_KEY * scale * 0.46))
    value = -max(7, round(FULL_KEY * scale * 0.36))
    for pos, x, y, w in cells:
        x1, y1 = 1 + (x - left) * scale, 1 + (y - top) * scale
        char, extra = chars.get(pos["id"], "").strip(), altgr.get(pos["id"], "")
        cell = (heat or {}).get(pos["id"]) if char else None
        fill, ink = (cell["fill"], cell["ink"]) if cell else (BUTTON if char else "", BUTTON_TEXT)
        canvas.create_rectangle(x1, y1, x1 + w * scale, y1 + key_h, fill=fill, outline=SLOT, tags="key")
        shift = px(3) if extra else 0
        canvas.create_text(x1 + w * scale / 2 - shift, y1 + key_h * (0.32 if cell else 0.5) + shift / 3, text=char,
                           fill=ink, font=(FONT, round(size * 0.72) if cell else size, "bold"), tags="char")
        if cell:
            canvas.create_text(x1 + w * scale / 2, y1 + key_h - 1, text=cell["text"], anchor="s", fill=ink,
                               font=(FONT, value), tags="value")
        if extra:
            canvas.create_text(x1 + w * scale - 1, y1, text=extra, anchor="ne", fill=ink if cell else ACCENT, font=(FONT, small, "bold"),
                               tags="altgr")
    canvas.config(width=width, height=round(max(y for _, _, y, _ in cells) * scale - top * scale + key_h + 3))
