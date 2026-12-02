"""Вікно «Графіки» тренажера: два графіки швидкості один під одним (tk.Canvas, без залежностей).

    open_charts(tw) -> ChartsWindow

«Останній прогін» — як мінялась швидкість по словах щойно дописаного рядка (trainer.speed_curve);
«Усі прогони» — швидкість кожного дописаного рядка (trainer_history.json, trainer.load_history),
тонкою лінією — середнє останніх AVG_RUNS. Немодальне: тренування триває, графіки оновлюються
після кожного дописаного рядка (TrainerWindow._on_key -> refresh). Дочірнє вікно тренажера —
тому працює і під його grab.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox

from core import trainer
from core.models import Finger
from uiux import tooltip
from uiux.theme import ACCENT, BG, FINGER_COLORS, FONT, PANEL, SLOT, TEXT, TEXT_DIM, px
from uiux.widgets import keep_on_screen

CHART_W, CHART_H = 600, 210           # розмір полотна графіка (до масштабу екрана)
PAD_L, PAD_R, PAD_T, PAD_B = 52, 14, 30, 26
AVG_RUNS = 10                         # «Усі прогони»: середнє стількох останніх
MAX_DOTS = 60                         # більше точок — лише лінія (кружечки зливаються)
AVG_COLOR = FINGER_COLORS[Finger.MIDDLE]
EMPTY_TEXT = "Ще нема прогонів"


def _nice_max(value: float) -> float:
    """Верх осі: трохи вище за максимум, кругле число (50, 100, 200…)."""
    top = max(value * 1.1, 50.0)
    step = 50 if top <= 300 else 100 if top <= 1000 else 250
    return float(-(-top // step) * step)


def rolling_mean(values: list[float], n: int = AVG_RUNS) -> list[float]:
    """Середнє останніх n (до кожної точки включно; на початку — скільки є)."""
    out, total = [], 0.0
    for i, v in enumerate(values):
        total += v
        if i >= n:
            total -= values[i - n]
        out.append(total / min(i + 1, n))
    return out


def draw_chart(canvas: tk.Canvas, values: list[float], x_label: str, avg: list[float] | None = None) -> None:
    """Осі з підписами (зн/хв), лінія + точки (тег "point"), avg — тонка лінія (тег "avg").
    Порожньо — текст EMPTY_TEXT (тег "empty")."""
    c = canvas
    c.delete("all")
    w, h = px(CHART_W), px(CHART_H)
    x0, x1, y0, y1 = px(PAD_L), w - px(PAD_R), h - px(PAD_B), px(PAD_T)
    c.create_text(px(6), px(4), text="зн/хв", anchor="nw", fill=TEXT_DIM, font=(FONT, 9))
    c.create_text((x0 + x1) / 2, h - px(4), text=x_label, anchor="s", fill=TEXT_DIM, font=(FONT, 9))
    if not values:
        c.create_line(x0, y0, x1, y0, fill=SLOT)
        c.create_text((x0 + x1) / 2, (y0 + y1) / 2, text=EMPTY_TEXT, fill=TEXT_DIM, font=(FONT, 12),
                      tags="empty")
        return
    top = _nice_max(max(values + (avg or [])))
    ty = lambda v: y0 - (y0 - y1) * v / top
    for i in range(5):                                   # сітка й підписи осі Y
        v = top * i / 4
        c.create_line(x0, ty(v), x1, ty(v), fill=SLOT if i else TEXT_DIM)
        c.create_text(x0 - px(6), ty(v), text=f"{v:.0f}", anchor="e", fill=TEXT_DIM, font=(FONT, 9))
    n = len(values)
    tx = (lambda i: (x0 + x1) / 2) if n == 1 else (lambda i: x0 + (x1 - x0) * i / (n - 1))
    for i in sorted({0, n - 1}):                         # підписи осі X: перший і останній
        c.create_text(tx(i), y0 + px(3), text=str(i + 1), anchor="n", fill=TEXT_DIM, font=(FONT, 9))
    if avg and len(avg) > 1:
        c.create_line(*[xy for i, v in enumerate(avg) for xy in (tx(i), ty(v))], fill=AVG_COLOR,
                      width=1, tags="avg")
    if n > 1:
        c.create_line(*[xy for i, v in enumerate(values) for xy in (tx(i), ty(v))], fill=ACCENT,
                      width=px(2), tags="line")
    r = px(3) if n <= MAX_DOTS else px(1)
    for i, v in enumerate(values):
        c.create_oval(tx(i) - r, ty(v) - r, tx(i) + r, ty(v) + r, fill=ACCENT, outline="", tags="point")


def last_run_caption(curve: list[float], cpm: float | None) -> str:
    if not curve:
        return "Допиши рядок — тут буде, як мінялась швидкість від слова до слова."
    return (f"Відрізків: {len(curve)} · рядок {cpm:.0f} зн/хв · найшвидше {max(curve):.0f}"
            f" · найповільніше {min(curve):.0f}")


def all_runs_caption(history: list[dict]) -> str:
    if not history:
        return "Кожен дописаний рядок — точка тут; зберігається між запусками."
    cpms = [r["cpm"] for r in history]
    last = cpms[-AVG_RUNS:]
    return (f"Прогонів: {len(cpms)} · середнє {sum(last) / len(last):.0f} (останні {len(last)})"
            f" · найкраще {max(cpms):.0f} зн/хв")


class ChartsWindow:
    def __init__(self, tw):
        from uiux.trainer import _button
        self.tw = tw
        self.win = tk.Toplevel(tw.win)          # дочірнє: grab тренажера його не блокує
        tw.charts_window = self
        self.win.title("Графіки")
        self.win.configure(bg=BG)
        self.win.resizable(False, False)
        self.win.transient(tw.win)
        pad = px(16)
        self.canvases, self.captions = [], []
        for title, tip in (("Останній прогін", "Швидкість по словах щойно дописаного рядка: кожна точка — "
                                                "слово з пробілом після нього (зн/хв). Видно, де "
                                                "пригальмував."),
                           ("Усі прогони", "Швидкість кожного дописаного рядка на цій клавіатурі, від "
                                           "першого до останнього (зберігається між запусками). "
                                           f"Тонка лінія — середнє останніх {AVG_RUNS}.")):
            head = tk.Label(self.win, text=title, bg=BG, fg=TEXT, font=(FONT, 12, "bold"), anchor="w")
            head.pack(fill="x", padx=pad, pady=(px(12), px(2)))
            canvas = tk.Canvas(self.win, width=px(CHART_W), height=px(CHART_H), bg=PANEL, highlightthickness=0)
            canvas.pack(padx=pad)
            caption = tk.Label(self.win, bg=BG, fg=TEXT_DIM, font=(FONT, 10), anchor="w", justify="left")
            caption.pack(fill="x", padx=pad, pady=(px(2), 0))
            for widget in (head, canvas, caption):
                tooltip.add(widget, tip)
            self.canvases.append(canvas)
            self.captions.append(caption)
        self.last_canvas, self.all_canvas = self.canvases
        bottom = tk.Frame(self.win, bg=BG)
        bottom.pack(fill="x", padx=pad, pady=(px(12), pad))
        close = _button(bottom, "Закрити", self.close, small=False)
        close.pack(side="right")
        tooltip.add(close, "Закрити графіки (Esc). Тренування триває.")
        clear = _button(bottom, "Очистити історію", self._clear, small=False)
        clear.pack(side="left")
        tooltip.add(clear, "Забути всі прогони цієї клавіатури (спитає ще раз). Статистику по літерах "
                           "не чіпає — для неї «Скинути статистику» в тренажері.")
        self.win.bind("<Escape>", lambda e: self.close())
        self.win.bind("<KeyPress>", self._on_key)
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self.refresh()
        self._place()

    def _place(self):
        """Праворуч від тренажера (не влазить — куди влізе на екрані)."""
        self.win.update_idletasks()
        t = self.tw.win
        self.win.geometry(f"+{t.winfo_rootx() + t.winfo_width() + px(8)}+{t.winfo_rooty()}")
        keep_on_screen(self.win)

    def _on_key(self, event):
        """Друк, поки фокус тут, — у тренажер (він сам забере фокус собі)."""
        if event.keysym == "Escape":
            return None
        return self.tw._on_key(event)

    def refresh(self):
        tw = self.tw
        draw_chart(self.last_canvas, tw.last_curve, "слова рядка →")
        self.captions[0].config(text=last_run_caption(tw.last_curve, tw.done_lines[-1][0] if tw.done_lines else None))
        cpms = [r["cpm"] for r in tw.history]
        draw_chart(self.all_canvas, cpms, "прогони →", rolling_mean(cpms) if len(cpms) > 1 else None)
        self.captions[1].config(text=all_runs_caption(tw.history))

    def _clear(self):
        if not messagebox.askyesno("Історія", "Забути всі прогони для цієї клавіатури?", parent=self.win):
            return
        trainer.clear_history(self.tw.geometry_name)
        self.tw.history = []
        self.refresh()

    def close(self):
        self.tw.charts_window = None
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        try:
            self.tw.win.focus_force()
        except tk.TclError:
            pass


def open_charts(tw) -> ChartsWindow:
    cw = getattr(tw, "charts_window", None)
    try:
        if cw is not None and cw.win.winfo_exists():
            cw.refresh()
            cw.win.lift()
            return cw
    except tk.TclError:
        pass
    return ChartsWindow(tw)
