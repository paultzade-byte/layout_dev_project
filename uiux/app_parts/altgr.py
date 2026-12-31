"""AltGr на дошці: вибір боку (обома руками, клік по клавіші AltGr) і символи на AltGr (клік у кут клавіші).
Однією рукою, коли AltGr тримає шар (лише ліва на ANSI / ISO), символ ставиться кліком по вільному місцю шару.

Перетягування символу з літери на літеру — board.py; логіка без Tk — core/altgr.py."""

import tkinter as tk
from config.main_config import start_layout
from core import altgr, personal
from uiux.app_parts.buttons import make_menu, popup_below
from uiux.theme import DROP_OK, DROP_TEXT, FONT, px

CORNER = 18        # px: правий верхній кут літерної клавіші, де з'являється «+»
CLICK_SLOP = 4     # px: зсув миші між натиском і відпусканням, що ще рахується кліком


class AltgrMixin:
    """Бік AltGr (обома руками) і додавання / зміна / прибирання AltGr-символів."""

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
        self.geometry["positions"] = self._hand_geometry(self.geometry_name, self._personal().hand)["positions"]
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
        """На цю клавішу можна поставити AltGr-символ: літера, не заморожена, пошук не йде. Однією рукою —
        лише основний шар (AltGr разом з клавішею шару не натиснути) і лише коли AltGr сам не тримає шар."""
        char = widget.key.char
        if self.hand_off and (widget.key.layer or self.geometry.get("altgr_layer") is not None):
            return False
        return ("altgr" in self.geometry and not self.processor.is_running and not widget.is_frozen
                and len(char) == 1 and bool(char.strip()) and not personal.is_filler(char))

    def _required_chars(self) -> list[str]:
        """Літери, без яких розкладка однієї руки неповна (решта на дошці — додані символи)."""
        return self._one_hand_chars(self.geometry_name, self.hand_off, start_layout(self.geometry_name))

    def _altgr_layer_spot(self, widget) -> bool:
        """Однією рукою, AltGr тримає шар: місце цього шару, вільне або з доданим символом (не літерою)."""
        key, layer = widget.key, self.geometry.get("altgr_layer")
        return (bool(self.hand_off) and layer is not None and key.layer == layer and len(key.char) == 1
                and not widget.is_frozen and not self.processor.is_running
                and (personal.is_filler(key.char) or key.char not in self._required_chars()))

    def _altgr_addable(self, widget, x: float, y: float) -> bool:
        """Точка — у порожньому куті літерної клавіші (або будь-де на вільному місці шару AltGr): тут «+»."""
        width, height = widget.size
        if personal.is_filler(widget.key.char):
            return 0 <= x <= width and 0 <= y <= height and self._altgr_layer_spot(widget)
        return (self._altgr_editable(widget) and not widget.altgr.get(widget.key.char)
                and width - px(CORNER) <= x <= width and 0 <= y <= px(CORNER))

    def _altgr_note_press(self, event) -> None:
        self._close_altgr_entry()
        widget, action = event.widget, None
        if self._is_altgr_key(widget) and not self.processor.is_running:
            action = lambda: self.show_altgr_menu(widget)       # noqa: E731
        elif (self._altgr_layer_spot(widget) or self._altgr_addable(widget, event.x, event.y)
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
        """Поле в куті клавіші: символ для AltGr+літера (або для місця на шарі AltGr). Enter — поставити
        (порожньо — прибрати), Esc — ні."""
        self._close_altgr_entry()
        letter, spot = widget.key.char, widget.key.position_id if self._altgr_layer_spot(widget) else None
        shown = widget.altgr.get(letter, "") if spot is None else "" if personal.is_filler(letter) else letter
        entry = tk.Entry(self.board, width=2, justify="center", font=(FONT, 14, "bold"), bd=0,
                         bg=DROP_OK, fg=DROP_TEXT, insertbackground=DROP_TEXT, highlightthickness=0)
        entry.insert(0, shown)
        entry.select_range(0, "end")
        slot = widget.current_slot
        entry.place(x=slot.x + slot.width, y=slot.y, anchor="ne")
        entry.lift()
        for key in ("<Return>", "<KP_Enter>"):
            entry.bind(key, lambda e: self._commit_altgr(letter, entry.get(), spot))
        entry.bind("<Escape>", lambda e: self._close_altgr_entry())
        entry.bind("<FocusOut>", lambda e: self._close_altgr_entry())
        self._altgr_entry = entry
        entry.focus_set()
        what = f"AltGr+«{letter}»" if spot is None else "цього місця на шарі AltGr"
        self.toasts.show(f"Впиши символ для {what} і натисни Enter. Порожньо — прибрати.")
        return entry

    def _close_altgr_entry(self) -> None:
        entry, self._altgr_entry = self._altgr_entry, None
        if entry is not None and entry.winfo_exists():
            entry.destroy()

    def _commit_altgr(self, letter: str, text: str, spot: int | None = None) -> bool:
        if not (self.set_altgr_symbol(letter, text) if spot is None else self.set_layer_symbol(spot, text)):
            return False                    # поле лишається — виправити
        self._close_altgr_entry()
        return True

    def set_layer_symbol(self, position_id: int, text: str) -> bool:
        """Символ text — на місце position_id шару AltGr (однією рукою; порожньо — прибрати)."""
        if self.processor.is_running:
            self.toasts.show("Спершу зупини оптимізацію (Stop).")
            return False
        try:
            changed = altgr.put_on_layer(self.layout, position_id, text, self._required_chars())
        except ValueError as error:
            self.toasts.show(str(error))
            return False
        if changed:
            self._rebuild_same_board()
            char = self.keys_by_position[position_id].char
            self.toasts.show("Символ прибрано, місце вільне." if personal.is_filler(char)
                             else f"«{char}» — на шарі AltGr.")
        return True

    def _rebuild_same_board(self) -> None:
        """Набір символів на дошці змінився — рушій і пошук треба зібрати наново (літери на місцях)."""
        self._rebuild_mode(self.geometry_name, self.layout, self.current_file, self.geometry.get("altgr"))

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
