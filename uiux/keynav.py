"""Керування кнопками з клавіатури (автор 2026-11-29; редагування розкладки — пізніше).

Tab / Shift+Tab — до наступної / попередньої кнопки (штатний обхід Tk), стрілки —
до найближчої кнопки в тому напрямку, Enter (і пробіл) — натиснути. Кнопка у фокусі
малюється світлою рамкою (див. RoundButton._draw / SearchButton._draw).

Вимкнені й сховані кнопки фокус пропускає. Вікно, де пробіл — це друк (тренажер),
позначається typing_window(): там пробіл кнопку не натискає, лише Enter.
"""

import tkinter as tk

_FLAG = "_keynav_typing"


def typing_window(win: tk.Misc):
    """У цьому вікні пробіл друкується, а не натискає кнопку у фокусі."""
    setattr(win, _FLAG, True)


class KeyNav:
    """Домішка до кнопки-Canvas. Клас має дати: _enabled() -> bool, _invoke(), _draw()
    і поле _focused (False до першого FocusIn)."""

    def _keynav_init(self):
        self._focused = False
        self.configure(takefocus=self._can_focus)
        self.bind("<FocusIn>", lambda e: self._set_focus(True), add="+")
        self.bind("<FocusOut>", lambda e: self._set_focus(False), add="+")
        for key in ("<Return>", "<KP_Enter>"):
            self.bind(key, self._key_invoke)
        self.bind("<space>", self._space)
        for key, d in (("<Left>", (-1, 0)), ("<Right>", (1, 0)), ("<Up>", (0, -1)), ("<Down>", (0, 1))):
            self.bind(key, lambda e, d=d: self._move(*d))

    def _can_focus(self, *_):
        try:
            return 1 if self._enabled() and self.winfo_viewable() else 0
        except tk.TclError:
            return 0

    def _set_focus(self, on):
        if self._focused != on:
            self._focused = on
            self._draw()

    def _key_invoke(self, _event=None):
        if self._enabled():
            self._invoke()
        return "break"

    def _space(self, _event=None):
        if getattr(self.winfo_toplevel(), _FLAG, False):
            return None                      # тренажер: пробіл іде на друк
        return self._key_invoke()

    def _move(self, dx, dy):
        target = nearest(self, dx, dy)
        if target is not None:
            target.focus_set()
        return "break"


def _center(w):
    return w.winfo_rootx() + w.winfo_width() / 2, w.winfo_rooty() + w.winfo_height() / 2


def focusables(top: tk.Misc) -> list:
    """Кнопки KeyNav цього вікна, на які зараз можна перейти."""
    out, stack = [], list(top.winfo_children())
    while stack:
        w = stack.pop()
        if isinstance(w, tk.Toplevel):
            continue                         # інше вікно (тренажер, пошук) — не наше
        stack.extend(w.winfo_children())
        if isinstance(w, KeyNav) and w._can_focus():
            out.append(w)
    return out


def nearest(widget, dx: int, dy: int):
    """Найближча кнопка в напрямку (dx, dy): відстань уздовж напрямку + утричі
    більший штраф за зсув убік (щоб ↓ ішов на ряд нижче, а не навскоси)."""
    mx, my = _center(widget)
    best, best_score = None, None
    for w in focusables(widget.winfo_toplevel()):
        if w is widget:
            continue
        cx, cy = _center(w)
        along = (cx - mx) * dx + (cy - my) * dy
        if along <= 1:
            continue
        across = abs((cx - mx) * dy) + abs((cy - my) * dx)
        score = along + 3 * across
        if best_score is None or score < best_score:
            best, best_score = w, score
    return best
