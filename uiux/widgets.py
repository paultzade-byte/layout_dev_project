"""Кнопка із заокругленими кутами (у tk.Button кутів не заокруглити).

Підтримує те, чим апка користується з tk.Button: command, text, font, bg, fg,
activebackground, disabledforeground, padx, pady, state; config()/cget()/["state"].
outline — колір рамки (2 px; None — без рамки), вимкнена кнопка — рамка disabledforeground.
style — вигляд за скіном (theme.BUTTON_STYLE): outline — як було (nostalgia); bar / led / ink / relief —
outline стає кольоровою міткою групи (смужка знизу / лінія зверху / зсунута тінь / нижній борт), рамка — line;
tint — заливка bg без рамки (колір групи make_button кладе в bg).
Клавіатура — uiux.keynav (Tab / стрілки / Enter); у фокусі — світла рамка FOCUS.
"""

import tkinter as tk

from uiux import smooth
from uiux.keynav import KeyNav
from uiux.screen_guard import frame_xy
from uiux.theme import BUTTON, BUTTON_DISABLED, BUTTON_STYLE, BUTTON_TEXT, KEY_LINE, LINE, TEXT, blend, px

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


BOARD_SIDE_ROOM = 120   # px (до масштабу): рамки вікна + поля дошки з обох боків


def board_width_room(win) -> int:
    """Скільки ширини дошка може зайняти на екрані (render.layer_arrangement: шари однієї руки
    в ряд чи стовпчиком і чи зменшувати дошку)."""
    return win.winfo_screenwidth() - px(BOARD_SIDE_ROOM)


BOARD_CHROME_H = 360    # px (до масштабу): усе у вікні, крім клавіш дошки (заголовок, штраф, кнопки, поля)


def board_height_room(win) -> int:
    """Скільки висоти клавіші дошки можуть зайняти на екрані (без заголовка вікна, панелі задач,
    штрафу й кнопок)."""
    return win.winfo_screenheight() - px(SCREEN_BOTTOM + TITLE_BAR + BOARD_CHROME_H)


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
    x, y = frame_xy(win)                           # рамка (як у geometry), не вміст
    anchor = _anchor(win, x, y, win.winfo_width(), win.winfo_height())
    nx, ny = _fit(win, x, y, anchor)
    if (nx, ny) != (x, y):
        win.geometry(f"+{nx}+{ny}")


_OWN = ("text", "command", "font", "bg", "fg", "activebackground", "disabledforeground",
        "padx", "pady", "state", "radius", "outline")

# скільки px (до масштабу) стиль додає до висоти / ширини кнопки (смужка, борт, тінь)
STYLE_EXTRA = {"bar": (2, 0), "relief": (3, 0), "ink": (3, 3)}


class ScrollBody(tk.Frame):
    """Вміст вікна, що прокручується, лише якщо не влазить в екран за висотою (довгий текст
    на ноутбуці з масштабом Windows 200%). Вміст — у self.body; коли все вже збудовано
    (і після кожної зміни вмісту) — fit(win): висота = вміст або залишок екрана, смуга прокрутки й
    коліщатко — лише тоді."""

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
            self.canvas.bind("<Destroy>", lambda e: self._wheel(False))
        elif self.bar.winfo_manager():                             # вміст поменшав — прокрутка вже не потрібна
            self.bar.pack_forget()
            for event in ("<Enter>", "<Leave>", "<Destroy>"):
                self.canvas.unbind(event)
            self._wheel(False)
            self.canvas.yview_moveto(0)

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
    def __init__(self, parent, text="", command=None, font=("TkDefaultFont", 10), bg=BUTTON,
                 fg=None, activebackground=None, disabledforeground=BUTTON_DISABLED,
                 padx=16, pady=6, radius=8, parent_bg=None, outline=None, style=None, line=None):
        super().__init__(parent, highlightthickness=0, bd=0, cursor="hand2",
                         bg=parent_bg or parent.cget("bg"))
        fg = fg or ("#ffffff" if BUTTON_STYLE == "outline" else BUTTON_TEXT)
        self._style = style or BUTTON_STYLE
        self._line = line or LINE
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
        if self._style != "outline":
            return self._draw_styled(w, h)
        super().configure(width=w, height=h)
        self.delete("all")
        smooth.forget(self, "all")
        normal = o["state"] == "normal"
        fill = o["activebackground"] if ((self._hover or getattr(self, "_focused", False)) and normal) else o["bg"]
        focused = getattr(self, "_focused", False) and normal
        shape = smooth.Shape() if smooth.enabled() else None
        r = min(px(o["radius"]), h // 2)
        if o["outline"] or focused:
            line = FOCUS if focused else o["outline"] if normal else o["disabledforeground"]
            b = px(2)
            if shape is not None:
                shape.rrect((0, 0, w, h), r, fill=fill, outline=line, width=b)
            else:
                self.create_polygon(_rounded(b / 2, b / 2, w - b / 2, h - b / 2, r),
                                    smooth=True, fill=fill, outline=line, width=b)
        elif shape is not None:
            shape.rrect((0, 0, w, h), r, fill=fill)
        else:
            self.create_polygon(_rounded(0, 0, w, h, r), smooth=True, fill=fill, outline="")
        if shape is not None:
            shape.put(self, "face")
        self.create_text(w / 2, h / 2, text=o["text"], font=o["font"], tags=("label",),
                         fill=o["fg"] if normal else o["disabledforeground"])
        super().configure(cursor="hand2" if normal else "")

    def _draw_styled(self, w, h):
        """Кнопка в стилі скіна (не outline): bar / led / tint / ink / relief."""
        o, style = self._o, self._style
        ex_h, ex_w = (px(n) for n in STYLE_EXTRA.get(style, (0, 0)))
        W, H = w + ex_w, h + ex_h
        super().configure(width=W, height=H)
        self.delete("all")
        smooth.forget(self, "all")
        shape = smooth.Shape() if smooth.enabled() else None
        normal = o["state"] == "normal"
        focused = getattr(self, "_focused", False) and normal
        fill = o["activebackground"] if ((self._hover or focused) and normal) else o["bg"]
        mark = (o["outline"] if normal else o["disabledforeground"]) if o["outline"] else None
        line = self._line if normal else o["disabledforeground"]
        r = min(px(o["radius"]), H // 2)

        def poly(box, **kw):
            if shape is not None:   # PIL: контур і так усередині box, згладжено
                shape.rrect(box, min(r, (box[3] - box[1]) / 2), fill=kw.get("fill", ""),
                            outline=kw.get("outline", ""), width=kw.get("width", 1))
                return
            if kw.get("outline"):   # контур — всередині box (інакше нижній / правий край обрізано)
                d = int(kw.get("width", 1)) // 2      # Tk малює лінію по цілих пікселях
                box = (box[0] + d, box[1] + d, box[2] - d - 1, box[3] - d - 1)
            self.create_polygon(_rounded(*box, min(r, (box[3] - box[1]) // 2)), smooth=True, **kw)

        def rect(box, fill):
            if shape is not None:
                shape.rect(box, fill)
            else:
                self.create_rectangle(*box, fill=fill, outline="", width=0)
        one = 1
        if style == "bar":
            bar = px(4)
            poly((0, 0, W, H), fill=mark or fill, outline="")
            if mark:      # обличчя над смужкою; низ обличчя — прямий
                poly((0, 0, W, H - bar), fill=fill, outline="")
                rect((0, H / 2, W, H - bar), fill)
            poly((0, 0, W, H), fill="", outline=line, width=one)      # рамка — поверх усього
        elif style == "led":
            poly((0, 0, W, H), fill=fill, outline="" if mark else line, width=one)
            if mark:
                poly((r, px(3), W - r, px(5)), fill=mark, outline="")
        elif style == "tint":
            poly((0, 0, W, H), fill=fill, outline="" if mark is not None or o["bg"] != BUTTON else line,
                 width=one)
        elif style == "ink":
            off = ex_h
            poly((off, off, W, H), fill=mark or line, outline="")
            poly((one, one, W - off, H - off), fill=fill, outline=line, width=px(2))
        else:   # relief
            edge = ex_h
            poly((0, 0, W, H), fill=mark or blend(KEY_LINE, fill, 0.8), outline="")
            poly((0, 0, W, H - edge), fill=fill, outline="" if mark else line, width=one)
        if focused:
            b = px(2)
            poly((0, 0, W - ex_w, H - ex_h), fill="", outline=FOCUS, width=b)
        if shape is not None:
            shape.put(self, "face")
        self.create_text((W - ex_w) / 2, (H - ex_h) / 2 + (px(1) if style == "led" and mark else 0),
                         text=o["text"], font=o["font"], fill=o["fg"] if normal else o["disabledforeground"],
                         tags=("label",))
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


class IconButton(RoundButton):
    """Кнопка-піктограма (icon: "gear" — налаштування, "files" — меню файлів): та сама RoundButton
    (стиль скіна, hover, клавіатура), лише замість тексту — малюнок кольору тексту кнопки."""

    def __init__(self, parent, icon: str, command=None, **kw):
        self._icon = icon
        kw.setdefault("text", "\u2003\u2003")      # місце під малюнок — ширина ~2 літери
        super().__init__(parent, command=command, **kw)

    def _draw(self):
        super()._draw()
        if not hasattr(self, "_icon"):
            return
        box = self.bbox("label")
        if not box:
            return
        cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        size = (box[3] - box[1]) * 0.95
        o = self._o
        normal = o["state"] == "normal"
        color = o["fg"] if normal else o["disabledforeground"]
        face = o["activebackground"] if ((self._hover or getattr(self, "_focused", False)) and normal) else o["bg"]
        draw_icon(self, self._icon, cx, cy, size, color, face=face)


GEAR_TEETH = 8
GEAR_ROOT = 0.80        # радіус западин / зовнішній
GEAR_HOLE = 0.26        # отвір осі (всередині кільця) / зовнішній


def gear_points(cx: float, cy: float, r: float, inset: float = 0.0, steps: int = 6) -> list[tuple[float, float]]:
    """Контур шестерні (вектор): GEAR_TEETH зубців-трапецій (верх вужчий за основу), між ними — дуга
    кола GEAR_ROOT·r; перший зубець — угорі. Однаковий у будь-якому розмірі.
    inset — контур, зсунутий усередину на стільки (внутрішній край лінії контурної шестерні)."""
    import math
    step = 2 * math.pi / GEAR_TEETH
    tip, root = r - inset, r * GEAR_ROOT - inset
    root_half = step * 0.28 - inset / (r * GEAR_ROOT)      # зубець вужчає на inset з обох боків
    tip_half = step * 0.16 - inset / r
    pts = []
    for i in range(GEAR_TEETH):
        a = i * step - math.pi / 2
        a0, a1 = a - step + root_half, a - root_half
        for k in range(steps + 1):
            b = a0 + (a1 - a0) * k / steps
            pts.append((cx + root * math.cos(b), cy + root * math.sin(b)))
        if tip_half > 0:
            for b in (a - tip_half, a + tip_half):
                pts.append((cx + tip * math.cos(b), cy + tip * math.sin(b)))
    return pts


def draw_icon(canvas, icon: str, cx: float, cy: float, size: float, color: str, tag: str = "icon",
              face: str | None = None) -> None:
    """Піктограма розміром size з центром (cx, cy): gear — шестерня, files — тека; обидві контурні, лінія w.
    face — колір під піктограмою (обличчя кнопки): ним вирізано нутро шестерні й змішано згладжені краї."""
    canvas.delete(tag)
    smooth.forget(canvas, tag)
    r = size / 2
    w = max(1.5, size / 8)
    if icon == "gear":
        face = face or tk.Canvas.cget(canvas, "bg")
        rg = r * 1.05
        line = max(1.2, size / 12)      # тонша за теку: у шестерні два контури поруч
        hole = rg * GEAR_HOLE

        def circle(rad):
            return cx - rad, cy - rad, cx + rad, cy + rad
        layers = [("p", gear_points(cx, cy, rg), color), ("p", gear_points(cx, cy, rg, inset=line), face),
                  ("e", circle(hole + line), color), ("e", circle(hole), face)]
        shape = smooth.Shape() if smooth.enabled() else None
        for kind, geo, fill in layers:
            if shape is not None:
                (shape.polygon if kind == "p" else shape.ellipse)(geo, fill)
            elif kind == "p":
                canvas.create_polygon(geo, fill=fill, outline="", tags=(tag,))
            else:
                canvas.create_oval(*geo, fill=fill, outline="", tags=(tag,))
        if shape is not None:
            shape.put(canvas, tag, bg=face)
    else:   # files: тека з вушком
        x0, x1 = cx - r * 1.1, cx + r * 1.1
        y0, y1 = cy - r * 0.8, cy + r * 0.8
        canvas.create_polygon([x0, y0, x0 + r * 0.8, y0, x0 + r * 1.05, y0 + r * 0.3, x1, y0 + r * 0.3, x1, y1, x0, y1],
                              fill="", outline=color, width=w, joinstyle="round", tags=(tag,))
        canvas.create_line(x0, y0 + r * 0.62, x1, y0 + r * 0.62, fill=color, width=w, tags=(tag,))


def emblem(parent, size: int = 30, bg: str | None = None):
    """Емблема «Ї» (верхня смуга нових скінів): ковпачок клавіші в стилі скіна, стовбур літери —
    колір тексту клавіші, дві крапки — ACCENT (дві половинки спліт-клавіатури)."""
    from core.models import Finger
    from uiux import keycap, theme
    s = px(size)
    c = tk.Canvas(parent, width=s, height=s, bg=bg or parent.cget("bg"), highlightthickness=0, bd=0)
    keycap.draw(c, 1, 1, s - 1, s - 1, Finger.INDEX, tag="cap",
                style=theme.KEY_STYLE if theme.KEY_STYLE != "fill" else "tint")
    lift = px(keycap.BOTTOM.get(theme.KEY_STYLE, 0))
    mid = s / 2 - (px(1) if theme.KEY_STYLE == "ink" else 0)
    stem_w, top, bottom = max(2, s * 0.15), s * 0.44, s - px(6) - lift
    c.create_rectangle(mid - stem_w / 2, top, mid + stem_w / 2, bottom, fill=theme.KEY_TEXT, outline="",
                       width=0)
    d, gap, dot_y = max(3, s * 0.18), s * 0.16, s * 0.28
    for x in (mid - gap, mid + gap):
        c.create_oval(x - d / 2, dot_y - d / 2, x + d / 2, dot_y + d / 2, fill=theme.ACCENT, outline="")
    return c
