"""Кнопка із заокругленими кутами (у tk.Button кутів не заокруглити).

Підтримує те, чим апка користується з tk.Button: command, text, font, bg, fg,
activebackground, disabledforeground, padx, pady, state; config()/cget()/["state"].
outline — колір рамки (2 px; None — без рамки), вимкнена кнопка — рамка disabledforeground.
Клавіатура — uiux.keynav (Tab / стрілки / Enter); у фокусі — світла рамка FOCUS.
"""

import tkinter as tk

from uiux.keynav import KeyNav
from uiux.theme import TEXT, px

FOCUS = TEXT                # рамка кнопки у фокусі клавіатури

SCREEN_BOTTOM = 48          # запас знизу екрана (панель задач Windows 11 — 48), px до масштабування
TITLE_BAR = 32              # заголовок вікна від віконного менеджера (не входить у reqheight)


def fit_on_screen(x: int, y: int, w: int, h: int, sw: int, sh: int, bottom: int = 0,
                  anchor: tuple[int, int] | None = None) -> tuple[int, int]:
    """Лівий верхній кут вікна w×h, зсунутий так, щоб воно цілком влазило в екран sw×sh
    (знизу — запас bottom). Не влазить — притискається до лівого / верхнього краю.
    anchor — точка, біля якої ставимо вікно (центр батьківського): якщо вона поза sw×sh, це
    інший монітор (на Windows winfo_screenwidth/height — лише основний) — позицію не чіпаємо."""
    if anchor is not None and not (0 <= anchor[0] < sw and 0 <= anchor[1] < sh):
        return x, y
    x = max(0, min(x, sw - w))
    y = max(0, min(y, sh - bottom - h))
    return x, y


def screen_room(win) -> int:
    """Скільки висоти вміст вікна може зайняти на екрані (без заголовка й панелі задач)."""
    return win.winfo_screenheight() - px(SCREEN_BOTTOM) - px(TITLE_BAR)


def _fit(win, x, y, anchor) -> tuple[int, int]:
    w, h = win.winfo_reqwidth(), win.winfo_reqheight() + px(TITLE_BAR)
    return fit_on_screen(x, y, w, h, win.winfo_screenwidth(), win.winfo_screenheight(),
                         px(SCREEN_BOTTOM), anchor)


def _anchor(win, x: int, y: int, w: int, h: int) -> tuple[int, int]:
    """Точка прямокутника x,y,w,h, найближча до центру екрана: на екрані, якщо прямокутник хоч
    частково на ньому (тоді вікно притискаємо до екрана), і поза ним — лише коли весь прямокутник
    на іншому моніторі (тоді позицію не чіпаємо, див. fit_on_screen)."""
    sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
    return min(max(sw // 2, x), x + max(0, w - 1)), min(max(sh // 2, y), y + max(0, h - 1))


def place_over(win, over, y=None) -> None:
    """Поставити Toplevel win по центру вікна over (y — свій верх, None — центр і по вертикалі),
    але цілком у межах екрана. Розмір — з reqwidth/reqheight (після update_idletasks)."""
    win.update_idletasks()
    w, h = win.winfo_reqwidth(), win.winfo_reqheight() + px(TITLE_BAR)
    cx = over.winfo_rootx() + over.winfo_width() // 2
    cy = over.winfo_rooty() + over.winfo_height() // 2
    x = cx - w // 2
    if y is None:
        y = cy - h // 2
    anchor = _anchor(win, over.winfo_rootx(), over.winfo_rooty(), over.winfo_width(), over.winfo_height())
    x, y = _fit(win, x, y, anchor)
    win.geometry(f"+{x}+{y}")


def keep_on_screen(win) -> None:
    """Вікно змінило розмір на місці — підсунути, щоб і далі цілком було на екрані."""
    win.update_idletasks()
    x, y = win.winfo_x(), win.winfo_y()           # рамка вікна (як у geometry), не вміст
    anchor = _anchor(win, x, y, win.winfo_width(), win.winfo_height())
    nx, ny = _fit(win, x, y, anchor)
    if (nx, ny) != (x, y):
        win.geometry(f"+{nx}+{ny}")


_OWN = ("text", "command", "font", "bg", "fg", "activebackground", "disabledforeground",
        "padx", "pady", "state", "radius", "outline")


class ScrollBody(tk.Frame):
    """Вміст вікна, що прокручується, лише якщо не влазить в екран за висотою (довгий текст
    на ноутбуці з масштабом Windows 200%). Вміст — у self.body; коли все вже збудовано —
    fit(win): висота = вміст або залишок екрана, смуга прокрутки й коліщатко — лише тоді."""

    def __init__(self, parent, bg):
        super().__init__(parent, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.bar = tk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.bar.set)
        self.body = tk.Frame(self.canvas, bg=bg)
        self.canvas.create_window(0, 0, window=self.body, anchor="nw")
        self.scrolls = False

    def fit(self, win) -> None:
        win.update_idletasks()
        w, h = self.body.winfo_reqwidth(), self.body.winfo_reqheight()
        other = win.winfo_reqheight() - self.winfo_reqheight()     # що у вікні поза прокруткою
        room = screen_room(win) - max(0, other)
        self.scrolls = h > room
        self.canvas.configure(width=w, height=min(h, room), scrollregion=(0, 0, w, h))
        if self.scrolls:
            self.bar.pack(side="right", fill="y")
            # коліщатко — поки миша над вікном (bind_all: і над мітками всередині)
            self.canvas.bind("<Enter>", lambda e: self._wheel(True))
            self.canvas.bind("<Leave>", lambda e: self._wheel(False))

    def _wheel(self, on: bool) -> None:
        events = ("<MouseWheel>", "<Button-4>", "<Button-5>")
        for ev in events:
            if on:
                self.canvas.bind_all(ev, self._on_wheel)
            else:
                self.canvas.unbind_all(ev)

    def _on_wheel(self, e) -> None:
        if e.num == 4 or getattr(e, "delta", 0) > 0:
            self.canvas.yview_scroll(-3, "units")
        else:
            self.canvas.yview_scroll(3, "units")


def _rounded(x1, y1, x2, y2, r):
    return [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
            x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]


class RoundButton(KeyNav, tk.Canvas):
    def __init__(self, parent, text="", command=None, font=("TkDefaultFont", 10), bg="#2c313c",
                 fg="#ffffff", activebackground=None, disabledforeground="#888888",
                 padx=16, pady=6, radius=8, parent_bg=None, outline=None):
        super().__init__(parent, highlightthickness=0, bd=0, cursor="hand2",
                         bg=parent_bg or parent.cget("bg"))
        self._o = dict(text=text, command=command, font=font, bg=bg, fg=fg,
                       activebackground=activebackground or bg, disabledforeground=disabledforeground,
                       padx=padx, pady=pady, state="normal", radius=radius, outline=outline)
        self._hover = False
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))
        self.bind("<ButtonRelease-1>", self._click)
        self._keynav_init()
        self._draw()

    def _enabled(self):
        return self._o["state"] == "normal" and bool(self._o["command"])

    def _invoke(self):
        self._o["command"]()

    def _set_hover(self, on):
        self._hover = on
        self._draw()

    def _click(self, event):
        inside = 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height()
        if inside and self._o["state"] == "normal" and self._o["command"]:
            self._o["command"]()

    def _draw(self):
        o = self._o
        # міряємо через tk-команди: об'єкти tkfont.Font, створені на кожне малювання,
        # прибираються вже після знищення інтерпретатора і валять процес (segfault)
        w = int(self.tk.call("font", "measure", o["font"], o["text"])) + 2 * px(o["padx"])
        h = int(self.tk.call("font", "metrics", o["font"], "-linespace")) + 2 * px(o["pady"])
        super().configure(width=w, height=h)
        self.delete("all")
        normal = o["state"] == "normal"
        fill = o["activebackground"] if ((self._hover or getattr(self, "_focused", False)) and normal) else o["bg"]
        focused = getattr(self, "_focused", False) and normal
        if o["outline"] or focused:
            line = FOCUS if focused else o["outline"] if normal else o["disabledforeground"]
            b = px(2)
            self.create_polygon(_rounded(b / 2, b / 2, w - b / 2, h - b / 2, min(px(o["radius"]), h // 2)),
                                smooth=True, fill=fill, outline=line, width=b)
        else:
            self.create_polygon(_rounded(0, 0, w, h, min(px(o["radius"]), h // 2)), smooth=True, fill=fill, outline="")
        self.create_text(w / 2, h / 2, text=o["text"], font=o["font"],
                         fill=o["fg"] if normal else o["disabledforeground"])
        super().configure(cursor="hand2" if normal else "")

    def configure(self, cnf=None, **kw):
        kw.update(cnf or {})
        own = {k: kw.pop(k) for k in list(kw) if k in _OWN}
        if kw:
            super().configure(**kw)
        if own:
            self._o.update(own)
            self._draw()

    config = configure

    def cget(self, key):
        return self._o[key] if key in self._o else super().cget(key)

    __getitem__ = cget
