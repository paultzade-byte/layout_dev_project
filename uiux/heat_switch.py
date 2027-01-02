"""Кнопки теплових мап «Частота» / «Незручність»: затиснути — мапа, поки тримаєш; клік — лишити, ще клік — вимкнути.
Спільне для головного вікна (app_parts/tips.py) і «Порівняння» (compare_window.py)."""

import time

from uiux.theme import ACCENT, ACCENT_TEXT, BUTTON, BUTTON_HOVER, TEXT

HEAT_KINDS = (("pain", "Незручність"), ("freq", "Частота"))


class HeatSwitch:
    """Чекає від вікна _show_heat(kind | None) — намалювати мапу; воно ж кличе _paint_heat_buttons()."""

    HEAT_CLICK_S = 0.35  # коротше — клік (перемикач), довше — «подивитись і відпустити»

    def _init_heat(self) -> None:
        self.heat_shown = None     # яка мапа зараз: None / "freq" / "pain"
        self.heat_latched = None   # що лишається після відпускання
        self.heat_buttons = {}

    def _add_heat_button(self, kind: str, button):
        for n in (1, 3):
            button.bind(f"<ButtonPress-{n}>", lambda e: self._heat_press(kind), add="+")
            button.bind(f"<ButtonRelease-{n}>", lambda e: self._heat_release(kind), add="+")
        self.heat_buttons[kind] = button
        return button

    def _paint_heat_buttons(self) -> None:
        for kind, button in self.heat_buttons.items():
            on = kind == self.heat_latched
            button.config(bg=ACCENT if on else BUTTON, fg=ACCENT_TEXT if on else TEXT,
                          activebackground=ACCENT if on else BUTTON_HOVER)

    def _heat_press(self, kind):
        if self.heat_buttons[kind].cget("state") == "disabled":
            return
        self._heat_pressed = (kind, time.monotonic())
        self._show_heat(kind)

    def _heat_release(self, kind):
        pressed = getattr(self, "_heat_pressed", None)
        self._heat_pressed = None
        if pressed is None or pressed[0] != kind:
            return
        if time.monotonic() - pressed[1] < self.HEAT_CLICK_S:   # клік — перемикач
            self.heat_latched = None if self.heat_latched == kind else kind
        self._show_heat(self.heat_latched)
