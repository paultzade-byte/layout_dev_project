"""«Порівняння» (uiux/compare_window.py) і готові українські розкладки на дошку (core/known_layouts.py)."""

from core import comparison, known_layouts
from core.evaluator import EvaluatorError
from core.layout_factory import build_layout
from uiux.app_parts.buttons import make_menu, popup_below


class CompareMixin:
    """Вікно порівняння розкладки на дошці з іншими; меню готових українських розкладок."""

    def show_comparison(self):
        """Відкрити «Порівняння» або підняти відкрите."""
        if self.hand_off:
            return None
        window = getattr(self, "_compare_window", None)
        if window is not None and window.exists():
            window.raise_()
            return window
        from uiux.compare_window import CompareWindow
        try:
            self._compare_window = CompareWindow(self)
        except EvaluatorError as error:
            self.toasts.show(f"Порівняння: {error}", kind="error")
            return None
        return self._compare_window

    def _sync_comparison(self) -> None:
        """Дошка / режим змінились, поки вікно відкрите. Однією рукою порівнювати нічого — закрити."""
        window = getattr(self, "_compare_window", None)
        if window is None or not window.exists():
            return
        if self.hand_off:
            window.close()
        else:
            window.refresh()

    def uses_own_fingers(self) -> bool:
        return bool(self._finger_specs())

    def ready_layout_name(self) -> str | None:
        """Назва готової української розкладки, що стоїть на дошці."""
        if self._ycuken_mode() and self._is_ycuken():
            return known_layouts.YCUKEN
        known = known_layouts.match_board({k.position_id: k.char for k in self.layout.keys}, self.geometry_name)
        return known.name if known else None

    def _is_ready_board(self) -> bool:
        """На дошці незмінена готова розкладка (стартова, ЙЦУКЕН, Манжара…): її завжди можна поставити знову."""
        if self.hand_off:
            return False
        ready = [(self.default_layout(self.geometry_name), None)]
        if self._ycuken_mode():
            ready.append((build_layout(self.geometry), None))
        ready += [(known_layouts.board_layout(k, self.geometry), k.board_altgr(self._default_altgr()))
                  for k in known_layouts.for_geometry(self.geometry_name)]
        return any(self._board_same(layout, altgr) for layout, altgr in ready)

    def _has_known_layouts(self) -> bool:
        return not self.hand_off and bool(known_layouts.for_geometry(self.geometry_name))

    def _ukrainian_items(self, menu, ycuken: bool = True):
        if ycuken:
            menu.add_command(label=known_layouts.YCUKEN, command=self.on_ycuken)
        for known in known_layouts.for_geometry(self.geometry_name):
            menu.add_command(label=known.name, command=lambda n=known.name: self.on_known_layout(n))
        return menu

    def show_ukrainian_menu(self):
        return popup_below(self._ukrainian_items(make_menu(self.root)), self.button_ycuken)

    def on_known_layout(self, name: str) -> bool:
        """Готова розкладка (ЙЦУКЕН, Манжара… або стартова) -> дошка; True — вона на дошці."""
        if name == known_layouts.YCUKEN:
            return self.on_ycuken()
        if name == comparison.DEFAULT_NAMES[self.geometry_name]:
            return self.on_default_layout()
        known = next(k for k in known_layouts.for_geometry(self.geometry_name) if k.name == name)
        note = ""
        if known.spare:
            note = (f"{' '.join(known.spare)} у ній лише на AltGr. Тут вони ще й на вільних клавішах: "
                    "без цього не порахувати штраф.")
        return self._reset_board(known_layouts.board_layout(known, self.geometry), name, name,
                                 altgr=known.board_altgr(self._default_altgr()) or None, note=note)
