"""Вікно «Пальці» (кнопка поруч з «Руки ▾»): людина каже, які пальці сильні, а які не працюють.

Макет — полотно редизайну, артборд «Вікно Пальці» (2026-12-19). На кожен палець — 6 кнопок:
«×» (вимкнено) і сила 1..5; вибрана — кольору акценту, слабші за неї — притишеним акцентом.
«Звичайні» — типові сили (core/personal.py DEFAULT_STRENGTH). Великий палець не налаштовується.

Не модальне, як «Налаштування»: друге натискання лише піднімає відкрите. Кожна зміна одразу
йде в on_change({"left.ring": 5, ...} — лише нетипові) -> bool; False (напр. іде пошук) —
вибір повертається назад. Рука, вимкнена в «Руки ▾» (hand_off), показана нулями й не редагується; її
збережені сили не губляться — повертаються разом з рукою (set_hand_off). Сили — людини (settings.json "finger_strength"), не розкладки.
"""

from __future__ import annotations

import tkinter as tk

from core import personal
from uiux import theme
from uiux.settings_window import section
from uiux.theme import ACCENT, BG, BUTTON, BUTTON_HOVER, BUTTON_TEXT, FONT, TEXT, TEXT_DIM, px
from uiux.widgets import RoundButton, place_over

HAND_TITLES = {"left": "Ліва рука", "right": "Права рука"}
FINGER_TITLES = {"pinky": "мізинець", "ring": "безіменний", "middle": "середній", "index": "вказівний"}
# від краю до центру: ліва — мізинець…вказівний, права — вказівний…мізинець (як на дошці)
HAND_ORDER = {"left": personal.FINGERS, "right": tuple(reversed(personal.FINGERS))}
PRESET_TITLE = "Звичайні"


def level_text(level: int) -> str:
    return "×" if level == 0 else str(level)


class FingersWindow:
    """FingersWindow.show(root, strengths, on_change, hand_off=None) — відкрити або підняти відкрите."""

    def __init__(self, root: tk.Misc, strengths: dict, on_change, program: str = "ukr-layout",
                 hand_off: str | None = None):
        self.on_change = on_change
        self.hand_off = hand_off
        self.levels = {f"{h}.{f}": personal.DEFAULT_STRENGTH[f] for h in personal.HANDS for f in personal.FINGERS}
        self.levels.update(personal.strengths_to_dict(personal.strengths_from_dict(strengths)))
        owner = root.winfo_toplevel()
        self.win = win = tk.Toplevel(root, bg=BG)
        win.withdraw()
        win.title("Пальці")
        win.transient(owner)
        win.resizable(False, False)
        win.bind("<Escape>", lambda e: self.close())
        win.protocol("WM_DELETE_WINDOW", self.close)
        theme.set_window_icon(win, program)

        body = tk.Frame(win, bg=BG)
        body.pack(fill="both", expand=True, padx=px(22), pady=(px(14), px(16)))
        head = tk.Frame(body, bg=BG)
        head.pack(fill="x")
        tk.Label(head, text="Пальці", bg=BG, fg=TEXT, font=(FONT, 15, "bold"), anchor="w").pack(side="left")
        self.button_preset = RoundButton(head, text=PRESET_TITLE, command=self.on_preset,
                                         font=(FONT, 10, "bold"), bg=BUTTON, fg=BUTTON_TEXT,
                                         activebackground=BUTTON_HOVER, disabledforeground=TEXT_DIM,
                                         padx=12, pady=4, radius=theme.RADIUS, parent_bg=BG)
        self.button_preset.pack(side="right")

        self.buttons: dict[str, dict[int, RoundButton]] = {}
        self.swatches: dict[str, tk.Frame] = {}     # колір пальця; вимкнений — сірий
        for hand in personal.HANDS:
            section(body, HAND_TITLES[hand])
            grid = tk.Frame(body, bg=BG)
            grid.pack(fill="x")
            grid.columnconfigure(0, minsize=px(130))
            for row, finger in enumerate(HAND_ORDER[hand]):
                key = f"{hand}.{finger}"
                name = tk.Frame(grid, bg=BG)
                name.grid(row=row, column=0, sticky="w", pady=px(2))
                swatch = tk.Frame(name, width=px(12), height=px(12), highlightthickness=1, highlightbackground=TEXT)
                swatch.pack(side="left", padx=(0, px(8)))
                self.swatches[key] = swatch
                tk.Label(name, text=FINGER_TITLES[finger], bg=BG, fg=TEXT, font=(FONT, 11)).pack(side="left")
                self.buttons[key] = {}
                for level in personal.STRENGTH_LEVELS:
                    b = RoundButton(grid, text=level_text(level), command=lambda k=key, v=level: self.pick(k, v),
                                    font=(FONT, 10, "bold"), bg=BUTTON, fg=BUTTON_TEXT,
                                    activebackground=BUTTON_HOVER, disabledforeground=TEXT_DIM,
                                    padx=9, pady=3, radius=6, parent_bg=BG)
                    b.grid(row=row, column=1 + level, padx=px(2), pady=px(2))
                    self.buttons[key][level] = b
        self._restyle()

        place_over(win, owner)
        win.deiconify()
        win.lift()
        win.focus_force()

    def strengths(self) -> dict:
        """Лише нетипові сили — як у settings.json."""
        return {k: v for k, v in self.levels.items() if v != personal.DEFAULT_STRENGTH[k.split(".")[1]]}

    def _off(self, key: str) -> bool:
        """Палець руки, вимкненої в «Руки ▾»."""
        return self.hand_off is not None and key.startswith(f"{self.hand_off}.")

    def shown_level(self, key: str) -> int:
        return 0 if self._off(key) else self.levels[key]

    def set_hand_off(self, hand_off: str | None) -> None:
        """«Руки ▾» змінили, поки вікно відкрите."""
        self.hand_off = hand_off
        self._restyle()

    def _restyle(self) -> None:
        """Вибрана сила — акцент; слабші за неї — притишений акцент (смужка «скільки сили»)."""
        soft = theme.blend(ACCENT, BUTTON, 0.4)
        for key, row in self.buttons.items():
            chosen = self.shown_level(key)
            state = "disabled" if self._off(key) else "normal"
            finger = personal_finger(key.split(".")[1])
            self.swatches[key].config(bg=theme.FINGER_COLORS[finger] if chosen else theme.SLOT)
            for level, b in row.items():
                if level == chosen:
                    bg, fg = (TEXT_DIM if level == 0 else ACCENT), theme.ACCENT_TEXT
                    if self._off(key):      # неактивна кнопка пише й обводить TEXT_DIM — фон блідіший, щоб «×» було видно
                        bg = theme.blend(TEXT_DIM, BUTTON, 0.25)
                elif 0 < level < chosen:
                    bg, fg = soft, BUTTON_TEXT
                else:
                    bg, fg = BUTTON, BUTTON_TEXT
                b.config(bg=bg, fg=fg, activebackground=theme.blend(TEXT, bg, 0.12), state=state)
        default = all(v == personal.DEFAULT_STRENGTH[k.split(".")[1]] for k, v in self.levels.items()
                      if not self._off(k))
        self.button_preset.config(state="disabled" if default else "normal")

    def _apply(self, levels: dict) -> bool:
        before = self.levels
        self.levels = levels
        if not self.on_change(self.strengths()):
            self.levels = before
            return False
        self._restyle()
        return True

    def pick(self, key: str, level: int) -> bool:
        if self._off(key):
            return False
        if self.levels[key] == level:
            return True
        return self._apply({**self.levels, key: level})

    def on_preset(self) -> bool:
        return self._apply({k: v if self._off(k) else personal.DEFAULT_STRENGTH[k.split(".")[1]]
                            for k, v in self.levels.items()})

    def exists(self) -> bool:
        try:
            return bool(self.win.winfo_exists())
        except tk.TclError:
            return False

    def close(self) -> None:
        if self.exists():
            self.win.destroy()

    def raise_(self) -> None:
        self.win.deiconify()
        self.win.lift()
        self.win.focus_force()

    @classmethod
    def show(cls, root: tk.Misc, strengths: dict, on_change, **kw) -> "FingersWindow":
        top = root.winfo_toplevel()
        current = getattr(top, "_fingers_window", None)
        if current is not None and current.exists():
            current.raise_()
            return current
        top._fingers_window = cls(top, strengths, on_change, **kw)
        return top._fingers_window


def personal_finger(name: str):
    """'ring' -> Finger.RING (ключ theme.FINGER_COLORS)."""
    from core.models import Finger
    return Finger[name.upper()]
