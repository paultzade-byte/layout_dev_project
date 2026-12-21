"""Розмір і положення головного вікна."""

import re
from uiux import layer_view, render
from uiux.app_parts.consts import TITLE_ALLOWANCE
from uiux.theme import px, ui_scale
from uiux.widgets import board_width_room


class WindowMixin:
    """Вікно під дошку й ряд кнопок, по центру екрана."""

    def _fit_window(self, exact_height: bool = False, height: int | None = None):
        """exact_height — висота рівно під вміст (після зміни режиму, щоб на
        нижчій дошці не лишалось порожнього місця від вищої).
        Вікно не менше за дошку, панель повзунків і ряд кнопок — і за
        шириною (інакше праві кнопки обрізаються), і за висотою (інакше
        обрізається нижній ряд, напр. пробіл ANSI після «Детальніше» на Corne).
        Клавіші стоять через place(), тож розмір дошки задаємо явно."""
        cells = render.key_cells(self.geometry, self.geometry_name, ui_scale(), board_width_room(self.root))
        board_w = max(x + width for _, x, _, width in cells) + 2 * px(layer_view.BASE_X)
        board_h = (max(y + render.cell_height(pos, self.geometry, ui_scale()) for pos, _, y, _ in cells)
                   + 2 * px(layer_view.BASE_Y))
        if self._zmk_mode():
            # вкладки шарів — на місці дошки, але вищі: під клавішами ще підпис
            # шару (не має обрізатись). Дошка редактора лишається без порожнечі,
            # вікно підлаштовується при зміні вкладки (show_tab)
            self.layer_view.config(width=board_w, height=self.layer_view.fit(max(board_w, 860)))
        self.board.config(width=board_w, height=board_h)
        self.root.update_idletasks()
        # ряд кнопок — з пружинами між групами (ButtonPanel.arrange), запас не потрібен
        buttons = self.button_panel.button_frame.winfo_reqwidth() + px(40)
        panel = self.knob_frame.winfo_reqwidth() + px(40) if getattr(self, "knobs_open", False) else 0
        # ширина — рівно під вміст: інакше після ширшого режиму (Corne -> Звичайна) вікно лишалось
        # широким, а пружини між кнопками розтягувались
        needed_w = max(px(900), board_w + px(40), buttons, panel, self.root.winfo_reqwidth())
        needed_h = max(px(450), self.root.winfo_reqheight())
        height = self.root.winfo_height() if height is None else height
        new_h = needed_h if exact_height else max(height, needed_h)
        self._resize(needed_w, new_h)

    def _resize(self, width, height):
        """Розмір вікна; лівий верхній кут лишається на місці (позицію Tk
        знає, бо на старті її задає _center_window). Якщо вікно після росту
        вилазить за екран — посуваємо назад у межі екрана."""
        self._size = (width, height)
        m = re.match(r"\d+x\d+([+-]-?\d+)([+-]-?\d+)$", self.root.geometry())
        if not m or not self.root.winfo_ismapped():
            self.root.geometry(f"{width}x{height}")
            return
        x, y = int(m.group(1)), int(m.group(2))
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        nx = max(0, min(x, sw - width - 4))
        ny = max(0, min(y, sh - height - TITLE_ALLOWANCE))
        if (nx, ny) == (x, y):
            self.root.geometry(f"{width}x{height}")
        else:
            self.root.geometry(f"{width}x{height}+{nx}+{ny}")

    def _center_window(self):
        """На старті — по центру екрана (інакше WM ставить куди завгодно,
        напр. у правий верхній кут з обрізаною правою частиною)."""
        self.root.update_idletasks()
        width, height = getattr(self, "_size", (self.width, self.heigh))
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        x = max(0, (sw - width) // 2)
        y = max(0, min((sh - height) // 2, sh - height - TITLE_ALLOWANCE))
        self.root.geometry(f"{width}x{height}+{x}+{y}")
