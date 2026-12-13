"""Клавіші дошки: KeyLabel (усі написи — фігури Canvas, без дочірніх віджетів: Windows), Slot, вигляд і розкладка напису."""

import tkinter as tk
from core import personal
from core.layout_factory import build_key_from_position
from core.models import Finger, Key
from uiux import keycap, render
from uiux.theme import (
    FILL_TEXT, FINGER_COLORS, FONT, FROZEN_BG, FROZEN_FG, KEY_FONT, KEY_STYLE, KEY_TEXT, PANEL, SLOT,
    TEXT_DIM, px,
)


def style_key(widget, border: str | None = None, finger: Finger | None = None) -> None:
    """Єдине місце, де задається вигляд клавіші. Під час перетягування:
    border — рамка (DROP_OK / DROP_BLOCKED), finger — зона пальця, в яку
    клавіша потрапить (попередній перегляд кольору)."""
    key = widget.key
    # cap — палець, у кольорі якого ковпачок у стилі скіна малює layout_key (uiux/keycap.py);
    # None — клавішу заливає сам віджет (старий вигляд, теплова мапа, заморожена)
    cap = None
    mod = key.position_id in getattr(widget, "mod_ids", ())
    # теплова мапа (core/heat.py): {position_id: {fill, ink, text}} — спільна для всіх клавіш
    heat_map = getattr(widget, "heat_map", None)
    cell = heat_map.get(key.position_id) if heat_map is not None else None
    if cell is not None:
        bg, fg = cell["fill"], cell["ink"]
    elif heat_map is not None and len(key.char) == 1 and key.char.strip():
        bg, fg = SLOT, TEXT_DIM            # літера без даних — сіра
    elif mod and KEY_STYLE != "fill":
        # службова клавіша (role mod: пробіл, ⌫, Shift…) у нових скінах — нейтральна, без бурштину
        # заморожених (у «Ностальгії» — як було: вона заморожена і так і виглядає)
        bg, fg = SLOT, TEXT_DIM
    elif widget.is_frozen:
        bg, fg = FROZEN_BG, FROZEN_FG
    elif KEY_STYLE == "fill" and finger is None and personal.is_filler(key.char):
        # порожнє місце (однією рукою): сіре з рамкою кольору пальця — інакше шар, повний
        # кольорових порожніх клавіш, читається як друга рука
        bg, fg = SLOT, TEXT_DIM
        border = border or FINGER_COLORS.get(key.finger, TEXT_DIM)
    elif KEY_STYLE == "fill":
        bg, fg = FINGER_COLORS.get(finger or key.finger, TEXT_DIM), FILL_TEXT
    else:   # ковпачок у стилі скіна; рамка підсвітки (перетягування) — колір дошки
        bg, fg, cap = PANEL, KEY_TEXT, finger or key.finger
    widget.cap = cap
    border = border or (TEXT_DIM if mod and KEY_STYLE != "fill" else FROZEN_FG if widget.is_frozen else bg)
    # службові клавіші (Shft, SPA...) — підписи як на картинці (render.MOD_LABELS)
    text = getattr(widget, "labels", {}).get(key.char, key.char)
    if personal.is_filler(text):      # порожнє місце на шарі (однією рукою) — без підпису
        text = ""
    widget.config(bg=bg, highlightthickness=px(2), highlightbackground=border, highlightcolor=border)
    widget.itemconfig(widget.text_id, text=text, fill=fg,
                      font=(FONT, 11, "bold") if len(text) > 2 else HEAT_KEY_FONT if cell is not None else KEY_FONT)
    # AltGr-символ клавіші (geometry["altgr"]: літера -> символ) — дрібно в
    # правому верхньому куті, як на картинці; іде за літерою при перетягуванні.
    # altgr_positions (Corne: ґ на шарі CYR_S) — прив'язаний до позиції, як риска homing.
    extra = "" if widget.is_frozen else _extra_char(widget, key)
    widget.itemconfig(widget.altgr_id, text=extra, fill=fg, state="normal" if extra else "hidden")
    layer = getattr(widget, "layer_holds", {}).get(key.position_id)
    widget.itemconfig(widget.layer_mark_id, text=layer_mark(layer) if layer else "", fill=fg,
                      state="normal" if layer else "hidden")
    widget.itemconfig(widget.note_id, text=cell["text"] if cell is not None else "", fill=fg,
                      state="normal" if cell is not None else "hidden")
    # риска орієнтира (F/J, geometry "homing") — належить місцю, не літері:
    # після перетягування клавіша з новим position_id перемальовується
    homing = key.position_id in getattr(widget, "homing_ids", ())
    widget.itemconfig(widget.homing_id, fill=fg, state="normal" if homing else "hidden")
    widget.heat_cell = cell is not None
    layout_key(widget)


# літера на тепловій мапі: нижче — відсоток, тож дрібніша за KEY_FONT (17), інакше
# хвостики у, р, ф обрізались / налазили на цифри
HEAT_KEY_FONT = (FONT, 14, "bold")


def layout_key(widget, width: int | None = None, height: int | None = None) -> None:
    """Розставляє написи клавіші під її розмір (і після snap_to_slot / <Configure>)."""
    w = width or widget.winfo_width()
    h = height or widget.winfo_height()
    if w <= 1 or h <= 1:                         # ще не показана — розмір з place
        w, h = getattr(widget, "size", (w, h))
    widget.size = (w, h)
    edge = px(2)                                 # рамка (highlightthickness)
    widget.coords(widget.altgr_id, w - px(5), px(2))
    widget.coords(widget.layer_mark_id, px(5), px(2))
    cap = getattr(widget, "cap", None)
    lift = px(keycap.BOTTOM.get(KEY_STYLE, 0)) if cap is not None else 0   # нижній борт / смужка ковпачка
    widget.coords(widget.note_id, w / 2, h - px(2))
    # з тепловою мапою — літера (дрібніша, HEAT_KEY_FONT) посередині між верхом і відсотком:
    # за справжніми розмірами шрифту, тож хвостики у, р, ф не налазять на цифри (Windows, 175%)
    note_box = widget.bbox(widget.note_id) if getattr(widget, "heat_cell", False) else None
    top = note_box[1] if note_box else h
    widget.coords(widget.text_id, w / 2, (edge + top) / 2 if note_box else h / 2)
    bottom = h - px(render.HOMING_BOTTOM + (11 if getattr(widget, "heat_cell", False) else 0)) - lift
    half = px(render.HOMING_W) / 2
    widget.coords(widget.homing_id, w / 2 - half, bottom - px(render.HOMING_H), w / 2 + half, bottom)
    if cap is not None:
        keycap.draw(widget, edge, edge, w - edge, h - edge, cap, tag="cap")
    elif KEY_STYLE != "fill":
        widget.delete("cap")


def layer_mark(layer: int) -> str:
    """Підпис мітки клавіші шару: шар 1 моделі = «шар 2» для людей (база — шар 1)."""
    return f"шар {layer + 1}"


def _extra_char(widget, key) -> str:
    """Другий символ клавіші: AltGr за літерою (звичайна) або прив'язаний до позиції (Corne: ґ)."""
    return (getattr(widget, "altgr", {}).get(key.char)
            or getattr(widget, "altgr_fixed", {}).get(key.position_id, ""))


class Slot:
    def __init__(self, position, x, y, width, height):
        slot_id = position["id"]
        self.id = slot_id
        self.x = x
        self.y = y
        self.width = width
        self.center_x = x + width / 2
        self.center_y = y + height / 2
        self.current_key = None  # the tkinter widget permanently anchored here
        self.finger = build_key_from_position(position).finger


class KeyLabel(tk.Canvas):
    """Клавіша дошки — одне полотно: літера, AltGr-символ, відсоток теплової мапи й риска
    орієнтира малюються на ньому (style_key / layout_key), без дочірніх віконець.
    Раніше це були tk.Label, покладені всередину клавіші (place): на Windows кожен —
    окреме вікно (HWND) зі своїм перемальовуванням, тож під час перетягування AltGr-символ
    зникав / не їхав за літерою, а відсотки теплових мап блимали."""
    key: Key
    is_frozen: bool
    current_slot: Slot

    def __init__(self, master, width: int, height: int):
        super().__init__(master, width=width, height=height, bd=0, highlightthickness=px(2),
                         cursor="hand2", takefocus=0)
        self.size = (width, height)
        self.text_id = self.create_text(0, 0, text="", justify="center")
        # підсвітка AltGr-символу під курсором (його можна тягнути на іншу літеру) — під символом
        self.altgr_bg_id = self.create_rectangle(0, 0, 0, 0, width=0, state="hidden")
        self.altgr_id = self.create_text(0, 0, text="", anchor="ne", font=(FONT, 10, "bold"), state="hidden")
        # мітка «шар N» на службовій клавіші, що тримає шар (однією рукою; тягнеться на іншу службову)
        self.layer_mark_id = self.create_text(0, 0, text="", anchor="nw", font=(FONT, 9, "bold"), state="hidden")
        self.note_id = self.create_text(0, 0, text="", anchor="s", font=(FONT, 8, "bold"), state="hidden")
        self.homing_id = self.create_rectangle(0, 0, 0, 0, width=0, state="hidden")
        self.bind("<Configure>", lambda e: layout_key(self, e.width, e.height))

    def lift(self, aboveThis=None):
        """Підняти саму клавішу над сусідами (у tk.Canvas lift — це tag_raise для фігур)."""
        tk.Misc.tkraise(self, aboveThis)

    def shown(self, item: int) -> str:
        """Текст напису, якщо його видно (для тестів і підказок): "" — схований."""
        return "" if self.itemcget(item, "state") == "hidden" else self.itemcget(item, "text")
