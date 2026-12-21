"""AltGr обома руками на дошці: вибір боку (клік по клавіші AltGr) і символи на AltGr (клік у кут клавіші).

Перетягування символу з літери на літеру — board.py; логіка без Tk — core/altgr.py."""

import tkinter as tk
from config.main_config import geometry_config
from core import altgr
from uiux.app_parts.buttons import make_menu, popup_below
from uiux.theme import DROP_OK, DROP_TEXT, FONT, px

CORNER = 18        # px: правий верхній кут літерної клавіші, де з'являється «+»
CLICK_SLOP = 4     # px: зсув миші між натиском і відпусканням, що ще рахується кліком


class AltgrMixin:
    """Бік AltGr і додавання / зміна / прибирання AltGr-символів (лише обома руками)."""

    _altgr_pressed = None      # (подія натиску, що зробити, якщо це клік)
    _altgr_entry = None        # відкрите поле вводу символу

    # --- бік -----------------------------------------------------------
    @property
    def _altgr_sides(self) -> dict:
        """{режим: бік AltGr обома руками}, вибраний / прочитаний з файлу в цій сесії."""
        return self.__dict__.setdefault("_altgr_sides_by_mode", {})

    def _altgr_side_for(self, name: str) -> str:
        """Бік AltGr режиму name: з цієї сесії, інакше — з його стартового файлу."""
        if name not in self._altgr_sides:
            path = self._session_start_layout(name)[1]
            self._altgr_sides[name] = (altgr.side_from_file(path) if path else None) or altgr.DEFAULT_SIDE
        return self._altgr_sides[name]

    def _altgr_file_fields(self) -> dict:
        """{id клавіші AltGr: поля для файлу}; однією рукою бік каже "layer_key"."""
        pid = None if self.hand_off else altgr.key_id(self.geometry)
        return {} if pid is None else {pid: {"altgr_side": altgr.side_of(self.geometry)}}

    def place_altgr(self, side: str) -> bool:
        """AltGr на дошці — ліворуч / праворуч. False — однією рукою, нема такої клавіші або йде пошук."""
        if (side not in altgr.SIDES or self.hand_off or self.processor.is_running
                or altgr.key_id(self.geometry) is None):
            return False
        if side == altgr.side_of(self.geometry):
            return True
        self._altgr_sides[self.geometry_name] = side
        self.geometry["positions"] = altgr.with_side(geometry_config(self.geometry_name), side)["positions"]
        self.positions_by_id = {p["id"]: p for p in self.geometry["positions"]}
        for key in self.layout.keys:
            self._resync_key_geometry(key)
        for widget in self.board.winfo_children():
            widget.destroy()
        self.slots, self.hovered_key = [], None
        self.build_grid()
        self.populate_initial_keys()
        self._notify_layout_changed()
        return True

    def show_altgr_menu(self, widget):
        menu = make_menu(self.root)
        self._altgr_place_var = tk.StringVar(value=altgr.side_of(self.geometry))   # посилання: інакше GC
        for side in altgr.SIDES:
            menu.add_radiobutton(label=altgr.SIDE_TITLES[side], value=side, variable=self._altgr_place_var,
                                 command=lambda s=side: self.place_altgr(s))
        return popup_below(menu, widget)

    # --- клік по клавіші (гачки board.py) --------------------------------
    def _is_altgr_key(self, widget) -> bool:
        return not self.hand_off and widget.key.position_id == altgr.key_id(self.geometry)

    def _altgr_editable(self, widget) -> bool:
        """На цю клавішу можна поставити AltGr-символ: літера, не заморожена, пошук не йде."""
        char = widget.key.char
        return ("altgr" in self.geometry and not self.hand_off and not self.processor.is_running
                and not widget.is_frozen and len(char) == 1 and bool(char.strip()))

    def _altgr_addable(self, widget, x: float, y: float) -> bool:
        """Точка — у порожньому куті літерної клавіші: тут «+»."""
        width = widget.size[0]
        return (self._altgr_editable(widget) and not widget.altgr.get(widget.key.char)
                and width - px(CORNER) <= x <= width and 0 <= y <= px(CORNER))

    def _altgr_note_press(self, event) -> None:
        self._close_altgr_entry()
        widget, action = event.widget, None
        if self._is_altgr_key(widget) and not self.processor.is_running:
            action = lambda: self.show_altgr_menu(widget)       # noqa: E731
        elif (self._altgr_addable(widget, event.x, event.y)
              or self._altgr_editable(widget) and self._altgr_hit(widget, event.x, event.y)):
            action = lambda: self.edit_altgr(widget)            # noqa: E731
            if not widget.altgr.get(widget.key.char):
                self._altgr_hover(widget, -1, -1)               # «+» не їде за літерою
        self._altgr_pressed = (event, action)

    def _altgr_click(self, event):
        """Дія кліку (миша не зрушила від натиску) або None."""
        pressed, self._altgr_pressed = self._altgr_pressed, None
        if pressed is None or pressed[1] is None:
            return None
        start, action = pressed
        moved = max(abs(event.x_root - start.x_root), abs(event.y_root - start.y_root),
                    abs(event.x - start.x), abs(event.y - start.y))
        return action if moved <= px(CLICK_SLOP) else None

    # --- символ ---------------------------------------------------------
    def edit_altgr(self, widget) -> tk.Entry:
        """Поле в куті клавіші: символ для AltGr+літера. Enter — поставити (порожньо — прибрати), Esc — ні."""
        self._close_altgr_entry()
        letter = widget.key.char
        entry = tk.Entry(self.board, width=2, justify="center", font=(FONT, 14, "bold"), bd=0,
                         bg=DROP_OK, fg=DROP_TEXT, insertbackground=DROP_TEXT, highlightthickness=0)
        entry.insert(0, widget.altgr.get(letter, ""))
        entry.select_range(0, "end")
        slot = widget.current_slot
        entry.place(x=slot.x + slot.width, y=slot.y, anchor="ne")
        entry.lift()
        for key in ("<Return>", "<KP_Enter>"):
            entry.bind(key, lambda e: self._commit_altgr(letter, entry.get()))
        entry.bind("<Escape>", lambda e: self._close_altgr_entry())
        entry.bind("<FocusOut>", lambda e: self._close_altgr_entry())
        self._altgr_entry = entry
        entry.focus_set()
        self.toasts.show(f"Впиши символ для AltGr+«{letter}» і натисни Enter. Порожньо — прибрати.")
        return entry

    def _close_altgr_entry(self) -> None:
        entry, self._altgr_entry = self._altgr_entry, None
        if entry is not None and entry.winfo_exists():
            entry.destroy()

    def _commit_altgr(self, letter: str, text: str) -> bool:
        if not self.set_altgr_symbol(letter, text):
            return False                    # поле лишається — виправити
        self._close_altgr_entry()
        return True

    def set_altgr_symbol(self, letter: str, text: str) -> bool:
        """AltGr+letter -> text (порожньо — прибрати). False — не можна (чому — у плашці)."""
        if self.processor.is_running:
            self.toasts.show("Спершу зупини оптимізацію (Stop).")
            return False
        before = dict(self.geometry["altgr"])
        try:
            after = altgr.with_symbol(before, letter, text)
        except ValueError as error:
            self.toasts.show(str(error))
            return False
        if after == before:
            return True
        self._set_altgr(after)
        self.redraw_keys()
        self._notify_layout_changed()
        self.toasts.show(f"AltGr+«{letter}» = «{after[letter]}»." if letter in after
                         else f"З AltGr+«{letter}» символ прибрано.")
        return True
