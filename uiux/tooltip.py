"""Підказки при наведенні (тултіпи) — для тих, хто не читає мануал.

Малюються всередині головного вікна (place), як і жовті плашки
(uiux/toast.py): без окремих Toplevel, з якими віконні менеджери
поводяться по-різному. З'являються після паузи, ховаються, щойно курсор
пішов або натиснуто кнопку миші.

Події <Enter>/<Leave> самі по собі ненадійні: їх не буває, коли віджет ховають під
курсором, коли клавіша переїжджає під нерухому мишу після
перетягування, під час затиснутої кнопки. Тому підказка конкретна до свого віджета:
- показується, лише якщо курсор саме зараз над ним (не над дочірнім віджетом зі своєю
  підказкою, не над чужою підказкою) і кнопки миші відпущені деякий час (QUIET_MS);
- поки видна, сама перевіряє курсор (POLL_MS) і зникає, щойно він пішов — навіть
  на саму підказку: під нею клавіші, до них має бути доступ;
- одночасно видна лише одна підказка на все застосування.

text — рядок або функція без аргументів (для віджетів, чий зміст міняється:
клавіші дошки, кнопки, що бувають недоступні); порожній текст — без підказки.
at_pointer — під курсором, а не під віджетом: для великих (дошка шарів, схема
тренажера), де «під віджетом» — далеко від миші.
"""

import time
import tkinter as tk

from uiux.theme import FONT, TEXT, TIP_BG, TIP_BORDER, px

DELAY_MS = 1000     # пауза перед показом: 0.6 с на Windows — надто швидко, підказки вискакували
POLL_MS = 120        # як часто видима підказка перевіряє, чи курсор ще над віджетом
QUIET_MS = 700       # після натискання / відпускання кнопки миші — тиша (перетягування)

_owners: dict[str, "Tooltip"] = {}   # шлях віджета -> його підказка (хто «власник» точки під курсором)
_active: "Tooltip | None" = None     # видима зараз
_mouse = {"down": False, "at": 0.0}  # стан кнопок миші (bind_all на кожен root)


def _watch_buttons(widget: tk.Widget) -> None:
    root = widget._root()          # один раз на інтерпретатор Tk (і на кожен новий root у тестах)
    if getattr(root, "_tooltip_buttons", False):
        return
    root._tooltip_buttons = True
    _mouse.update(down=False, at=0.0)   # новий root — події старого (закритого) не рахуються

    def press(_e):
        _mouse.update(down=True, at=time.monotonic())
        if _active is not None:
            _active._hide()

    def release(_e):
        _mouse.update(down=False, at=time.monotonic())

    root.bind_all("<ButtonPress>", press, add="+")
    root.bind_all("<ButtonRelease>", release, add="+")


BG = TIP_BG            # у «Ностальгії» — #2f3542 / #4a5263, у нових скінах — панель з лінією
BORDER = TIP_BORDER


class Tooltip:
    def __init__(self, widget: tk.Widget, text, delay: int = DELAY_MS, at_pointer: bool = False):
        self.widget, self.text, self.delay, self.at_pointer = widget, text, delay, at_pointer
        self._job = None
        self._tip = None
        self._poll = None
        _owners[str(widget)] = self
        _watch_buttons(widget)
        widget.bind("<Destroy>", self._forget, add="+")
        # add="+": не перебиваємо hover самої кнопки (RoundButton)
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")

    def _forget(self, event=None):
        if event is None or event.widget is self.widget:
            self._hide()
            if _owners.get(str(self.widget)) is self:
                del _owners[str(self.widget)]

    def _schedule(self, _event=None):
        self._cancel()
        if not _mouse["down"]:
            self._job = self.widget.after(self.delay, self._due)

    def pointer_here(self) -> bool:
        """Курсор зараз над цим віджетом: найближчий до точки під курсором віджет
        з підказкою — саме цей (дочірня мітка зі своєю підказкою — вже не наш)."""
        try:
            x, y = self.widget.winfo_pointerxy()
            w = self.widget.winfo_containing(x, y)
        except (tk.TclError, KeyError):
            return False
        while w is not None:
            owner = _owners.get(str(w))
            if owner is not None:
                return owner is self
            w = w.master
        return False

    def _due(self):
        """Пауза минула: показуємо, лише якщо курсор досі тут і миша спокійна."""
        self._job = None
        if not self.widget.winfo_exists():
            return
        quiet = (time.monotonic() - _mouse["at"]) * 1000 >= QUIET_MS
        if _mouse["down"] or not quiet:
            # щойно тягнули / клацали — спробуємо пізніше, якщо курсор лишиться
            self._job = self.widget.after(QUIET_MS, self._due)
            return
        if self.pointer_here():
            self._show()

    def _watch(self):
        self._poll = None
        if self._tip is None:
            return
        if _mouse["down"] or not self.widget.winfo_exists() or not self.widget.winfo_viewable() \
                or not self.pointer_here():
            self._hide()
            return
        self._poll = self.widget.after(POLL_MS, self._watch)

    def _cancel(self):
        if self._job is not None:
            try:
                self.widget.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None

    def _show(self):
        global _active
        self._job = None
        if not self.widget.winfo_exists():
            return
        text = self.text() if callable(self.text) else self.text
        if not text:
            return
        if _active is not None and _active is not self:
            _active._hide()
        self._hide()
        root = self.widget.winfo_toplevel()
        self._tip = tk.Label(root, text=text, bg=BG, fg=TEXT, font=(FONT, 10),
                             justify="left", wraplength=px(360), padx=px(10), pady=px(6),
                             highlightthickness=1, highlightbackground=BORDER)
        root.update_idletasks()
        w, h = self._tip.winfo_reqwidth(), self._tip.winfo_reqheight()
        if self.at_pointer:
            px_, py_ = self.widget.winfo_pointerxy()
            x = px_ - root.winfo_rootx() + px(12)
            y = py_ - root.winfo_rooty() + px(20)
            if y + h > root.winfo_height():      # знизу не влазить — над курсором
                y = py_ - root.winfo_rooty() - h - px(8)
        else:
            x = self.widget.winfo_rootx() - root.winfo_rootx()
            y = self.widget.winfo_rooty() - root.winfo_rooty() + self.widget.winfo_height() + 4
            if y + h > root.winfo_height():      # знизу не влазить — над віджетом
                y = self.widget.winfo_rooty() - root.winfo_rooty() - h - 4
        x = max(4, min(x, root.winfo_width() - w - 4))
        self._tip.place(x=x, y=max(4, y))
        self._tip.lift()
        self._tip.bind("<Enter>", self._hide)   # курсор на підказці — прибрати, під нею клавіші
        _active = self
        self._poll = self.widget.after(POLL_MS, self._watch)

    def _hide(self, _event=None):
        global _active
        self._cancel()
        if self._poll is not None:
            try:
                self.widget.after_cancel(self._poll)
            except tk.TclError:
                pass
            self._poll = None
        if self._tip is not None:
            try:
                self._tip.destroy()
            except tk.TclError:
                pass
            self._tip = None
        if _active is self:
            _active = None


def hide_all() -> None:
    """Прибрати видиму підказку (напр., на початку перетягування)."""
    if _active is not None:
        _active._hide()


def add(widget: tk.Widget, text, delay: int = DELAY_MS, at_pointer: bool = False) -> Tooltip:
    return Tooltip(widget, text, delay, at_pointer)
