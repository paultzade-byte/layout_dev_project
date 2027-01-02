"""Вікно «Порівняння»: сильні й слабкі сторони розкладки на дошці поруч з іншими (полярний графік + числа).

Дошка на графіку завжди; до неї — до MAX_PICKED розкладок зі списку (готові українські, стартова,
свій файл). «На дошку» — поставити готову розкладку на дошку (про збереження питає, лише коли є що втратити) і
показати дошку: вікно ховається, вибір лишається. «Частота» / «Незручність» — теплові мапи мініатюр.
Не модальне: дошку змінили — LayoutBuilderApp._notify_layout_changed кличе refresh(). Числа — core/comparison.py.
"""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

from config.paths import layouts_dir
from core import comparison, heat, known_layouts, user_layouts
from core.evaluator import AXES, EvaluatorError
from uiux import mini_board, polar, theme, tooltip
from uiux.app_parts.buttons import make_menu, popup_below
from uiux.app_parts.consts import SCORE_SCALE
from uiux.heat_switch import HEAT_KINDS, HeatSwitch
from uiux.settings_window import section
from uiux.theme import ACCENT, ACCENT_TEXT, BG, BUTTON, BUTTON_HOVER, BUTTON_TEXT, FONT, PANEL, TEXT, TEXT_DIM, px
from uiux.widgets import RoundButton, ScrollBody, keep_on_screen, place_over

MAX_PICKED = 3
BOARD = "На дошці"
CHART_W, CHART_H, CHART_R = 500, 430, 150
PREVIEW_W, PREVIEW_GAP = 330, 16          # мініатюри завжди однакові: до трьох — в ряд, чотири — 2×2
# ширина вікна стала, скільки б розкладок не вибрали: вільне місце — між графіком і списком
INNER_W, RIGHT_W = 1110, 540
NAME_MAX = 40            # назва файлу у списку
MENU_ROWS = 30           # «Мої розкладки»: довгу теку ділимо на стовпці
HOW = ("Далі від центра — краще. 0 — як середня випадкова розкладка, 100 — найкраще, що можна знайти "
       "лише за цією віссю. Усі 100 разом недосяжні. Площа фігури нічого не означає.")

HEAT_HINTS = {"freq": "Скільки відсотків натискань бере клавіша. Що світліша, то частіше; шкала кольору в усіх розкладок спільна.",
              "pain": "Скільки штрафу набігає через літеру на клавіші. Що світліша, то більше; шкала кольору в усіх розкладок спільна."}


def number(value: float, unit: str) -> str:
    return f"{value:.{2 if unit == 'u' else 1}f}".replace(".", ",") + {"%": "%", "u": " кл."}.get(unit, f" {unit}")


class CompareWindow(HeatSwitch):
    """app — LayoutBuilderApp: layout, geometry, geometry_name, on_known_layout(name)."""

    def __init__(self, app):
        self.app = app
        self.data = comparison.for_geometry(app.geometry_name)
        self.slots: dict[str, int] = {}        # {назва: слот 1..3}; колір не міняється, поки розкладку не зняли
        owner = app.root.winfo_toplevel()
        self.hidden = False                    # «На дошку» сховала вікно: вибір живий, числа — коли відкриють
        self.win = win = tk.Toplevel(app.root, bg=BG)
        win.withdraw()
        win.title("Порівняння")
        win.transient(owner)
        win.resizable(False, False)
        win.bind("<Escape>", lambda e: self.close())
        win.protocol("WM_DELETE_WINDOW", self.close)
        theme.set_window_icon(win, "ukr-layout")

        self.scroll = ScrollBody(win, BG)      # чотири мініатюри на малому екрані не влазять — прокрутка
        self.scroll.pack(fill="both", expand=True)
        body = tk.Frame(self.scroll.body, bg=BG)
        body.pack(fill="both", expand=True, padx=px(18), pady=(px(12), 0))
        bar = tk.Frame(self.scroll.body, bg=BG)
        bar.pack(fill="x", padx=px(18), pady=(px(12), 0))
        self._init_heat()
        for kind, title in reversed(HEAT_KINDS):
            self._add_heat_button(kind, self._button(bar, title, None)).pack(side="left", padx=(0, px(6)))
            tooltip.add(self.heat_buttons[kind], HEAT_HINTS[kind] + "\nЗатисни — мапа, поки тримаєш; клік — лишити, "
                                                                    "ще клік — вимкнути.")
        self._paint_heat_buttons()
        self.heat_note = tk.Label(bar, bg=BG, fg=TEXT_DIM, font=(FONT, 9), anchor="w")
        self.heat_note.pack(side="left", padx=(px(6), 0))
        # мініатюри показаних розкладок — на всю ширину вікна
        self.previews = tk.Frame(self.scroll.body, bg=BG)
        self.previews.pack(fill="x", padx=px(18), pady=(px(8), px(14)))
        tk.Frame(body, bg=BG, width=px(INNER_W), height=0).pack(side="top")
        left = tk.Frame(body, bg=BG)
        left.pack(side="left", anchor="n", padx=(0, px(18)))
        self.canvas = tk.Canvas(left, width=px(CHART_W), height=px(CHART_H), bg=PANEL, highlightthickness=0)
        self.canvas.pack()
        tk.Label(left, text=HOW, bg=BG, fg=TEXT_DIM, font=(FONT, 9), justify="left", anchor="w",
                 wraplength=px(CHART_W)).pack(fill="x", pady=(px(8), 0))
        self.note = tk.Label(left, bg=BG, fg=TEXT_DIM, font=(FONT, 9), justify="left", anchor="w",
                             wraplength=px(CHART_W))
        self.note.pack(fill="x", pady=(px(4), 0))
        right = tk.Frame(body, bg=BG)
        right.pack(side="right", anchor="n")
        tk.Frame(right, bg=BG, width=px(RIGHT_W), height=0).pack(side="top")
        self.list_title = section(right, f"Розкладки (до {MAX_PICKED})")
        self.list_frame = tk.Frame(right, bg=BG)
        self.list_frame.pack(fill="x")
        row = tk.Frame(right, bg=BG)
        row.pack(anchor="w", pady=(px(6), 0))
        self.button_mine = self._button(row, "Мої розкладки ▾", self.show_my_layouts)
        self.button_mine.pack(side="left")
        self.button_file = self._button(row, "Додати файл…", self.on_add_file)
        self.button_file.pack(side="left", padx=(px(6), 0))
        tooltip.add(self.button_mine, lambda: f"Збережені розкладки з теки {layouts_dir()} і її підтек.")
        section(right, "Бали")
        self.table = tk.Frame(right, bg=BG)
        self.table.pack(fill="x")

        self._pick_first()
        self.rebuild()
        place_over(win, owner)
        win.deiconify()
        win.lift()
        win.focus_force()

    def _button(self, parent, text, command) -> RoundButton:
        return RoundButton(parent, text=text, command=command, font=(FONT, 9, "bold"), bg=BUTTON, fg=BUTTON_TEXT,
                           activebackground=BUTTON_HOVER, disabledforeground=TEXT_DIM, padx=9, pady=3, radius=6,
                           parent_bg=BG)

    # --- вибір
    def _pick_first(self) -> None:
        self.slots = {next(iter(self.data.sources)): 1}

    def toggle(self, name: str) -> bool:
        if name in self.slots:
            del self.slots[name]
        else:
            free = [s for s in range(1, MAX_PICKED + 1) if s not in self.slots.values()]
            if not free:
                return False
            self.slots[name] = free[0]
        self.rebuild()
        return True

    def put_on_board(self, name: str) -> None:
        """Розкладка -> дошка, і одразу видно дошку; «Скасувати» в питанні — лишаємось тут."""
        if self.app.on_known_layout(name) and self.exists():
            self.hide()

    def on_add_file(self) -> None:
        path = filedialog.askopenfilename(parent=self.win, title="Розкладка для порівняння",
                                          initialdir=self.app._dialog_dir(),
                                          filetypes=[("Розкладка (JSON)", "*.json"), ("Усі файли", "*")])
        if path:
            self.add_path(path)

    def show_my_layouts(self) -> tk.Menu:
        """Меню розкладок із теки юзера, що підходять до клавіатури; підтеки — підменю."""
        if getattr(self, "_menu", None) is not None:
            self._menu.destroy()
        self._menu = menu = make_menu(self.win)
        tree = user_layouts.scan(layouts_dir(), self.data.fits)
        if tree.empty:
            menu.add_command(label="Нема розкладок для цієї клавіатури", state="disabled")
        self._fill_menu(menu, tree)
        return popup_below(menu, self.button_mine)

    def _fill_menu(self, menu: tk.Menu, folder: user_layouts.Folder) -> None:
        for inner in folder.folders:
            menu.add_cascade(label=inner.name, menu=self._submenu(menu, inner))
        if folder.folders and folder.files:
            menu.add_separator()
        for i, path in enumerate(folder.files):
            menu.add_command(label=path.stem, command=lambda p=path: self.add_path(p),
                             columnbreak=bool(i) and i % MENU_ROWS == 0)

    def _submenu(self, parent: tk.Menu, folder: user_layouts.Folder) -> tk.Menu:
        menu = make_menu(parent)
        self._fill_menu(menu, folder)
        return menu

    def add_path(self, path) -> None:
        """Файл розкладки — у список і на графік."""
        try:
            name = self.data.add_file(path, Path(path).stem[:NAME_MAX].strip())
        except ValueError as error:            # EvaluatorError і LayoutFileError — теж ValueError
            messagebox.showerror("Порівняння", f"{Path(path).name}: {error}", parent=self.win)
            return
        if name in self.slots:
            return                             # уже на графіку
        if len(self.slots) >= MAX_PICKED:      # місця нема — файл показуємо замість останньої
            del self.slots[max(self.slots, key=self.slots.get)]
        self.toggle(name)

    # --- показ
    def board_result(self) -> dict | None:
        chars = {k.position_id: k.char for k in self.app.layout.keys}
        try:
            return self.data.board(chars, self.app.geometry, BOARD)
        except EvaluatorError as error:
            self.problem = str(error)
            return None

    def shown(self) -> list[tuple[int, dict]]:
        """[(слот, оцінка)]: дошка, далі вибрані за слотами."""
        self.problem = ""
        board = self.board_result()
        picked = sorted((slot, name) for name, slot in self.slots.items())
        return ([(0, board)] if board else []) + [(slot, self.data.result(name)) for slot, name in picked]

    def rebuild(self) -> None:
        """Список, графік і таблиця (вибір або режим змінились)."""
        for child in self.list_frame.winfo_children():
            child.destroy()
        self.picks: dict[str, RoundButton] = {}
        self.to_board: dict[str, RoundButton] = {}
        full = len(self.slots) >= MAX_PICKED
        placeable = {self.data.default, *([known_layouts.YCUKEN] if known_layouts.YCUKEN in self.data.sources else []),
                     *(k.name for k in known_layouts.for_geometry(self.data.geometry_name))}
        # файли — лише поки вибрані: повернути можна з «Мої розкладки», а список не росте з кожною спробою
        names = [n for n in self.data.sources if n in self.slots or not self.data.from_file(n)]
        for row, name in enumerate(names):
            slot = self.slots.get(name)
            mark = tk.Canvas(self.list_frame, width=px(30), height=px(14), bg=BG, highlightthickness=0)
            mark.grid(row=row, column=0, padx=(0, px(6)))
            pick = self._button(self.list_frame, name, lambda n=name: self.toggle(n))
            pick.grid(row=row, column=1, sticky="w", pady=px(2))
            if slot:
                polar.swatch(mark, slot, px(30), px(14))
                pick.config(bg=ACCENT, fg=ACCENT_TEXT, activebackground=theme.blend(TEXT, ACCENT, 0.12))
            elif full:
                pick.config(state="disabled")
            self.picks[name] = pick
            if name in placeable:
                put = self._button(self.list_frame, "На дошку", lambda n=name: self.put_on_board(n))
                put.grid(row=row, column=2, sticky="e", padx=(px(12), 0), pady=px(2))
                self.to_board[name] = put
        self.list_frame.columnconfigure(2, weight=1)
        self.refresh()

    def refresh(self) -> None:
        """Дошка змінилась: інша клавіатура — новий список, інакше лише графік і числа."""
        if self.hidden:
            return                             # наздоженемо в raise_
        if self.app.geometry_name != self.data.geometry_name:
            self.data = comparison.for_geometry(self.app.geometry_name)
            self._pick_first()
            self.rebuild()
            return
        self._shown = shown = self.shown()
        polar.draw(self.canvas, AXES, [polar.Series(r["name"], {a: v["score"] for a, v in r["axes"].items()}, slot)
                                       for slot, r in shown], px(CHART_W), px(CHART_H), px(CHART_R))
        self._fill_table(shown)
        self._fill_previews(shown)
        self.note.config(text=self._note_text(shown))
        self.scroll.fit(self.win)
        if self.win.winfo_viewable():
            keep_on_screen(self.win)           # вікно виросло — щоб низ не зайшов за край екрана

    def _fill_table(self, shown) -> None:
        for child in self.table.winfo_children():
            child.destroy()
        self.cells: dict[tuple[str, str], str] = {}
        for col, (slot, r) in enumerate(shown, start=1):
            head = tk.Frame(self.table, bg=BG)
            head.grid(row=0, column=col, sticky="se", padx=(px(12), 0))
            mark = tk.Canvas(head, width=px(30), height=px(14), bg=BG, highlightthickness=0)
            mark.pack(anchor="e")
            polar.swatch(mark, slot, px(30), px(14))
            tk.Label(head, text=r["name"], bg=BG, fg=TEXT, font=(FONT, 9, "bold"), justify="right", anchor="e",
                     wraplength=px(108)).pack(anchor="e")
        for row, axis in enumerate(AXES, start=1):
            title = tk.Label(self.table, text=axis.title, bg=BG, fg=TEXT, font=(FONT, 10), anchor="w")
            title.grid(row=row, column=0, sticky="w")
            scale = self.data.scale[axis.id]
            tooltip.add(title, f"Виміряно: {axis.measure}.\n0 балів — {number(scale['random'], axis.unit)}, "
                               f"100 — {number(scale['best'], axis.unit)}.")
            for col, (_, r) in enumerate(shown, start=1):
                got = r["axes"][axis.id]
                self.cells[r["name"], axis.id] = f"{int(got['score'] + 0.5)}"
                cell = tk.Frame(self.table, bg=BG)
                cell.grid(row=row, column=col, sticky="e", padx=(px(12), 0))
                tk.Label(cell, text=number(got["value"], axis.unit), bg=BG, fg=TEXT_DIM, font=(FONT, 8)).pack(side="right")
                tk.Label(cell, text=self.cells[r["name"], axis.id], bg=BG, fg=TEXT, font=(FONT, 11, "bold")).pack(
                    side="right", padx=(0, px(4)))

    def _fill_previews(self, shown) -> None:
        for child in self.previews.winfo_children():
            child.destroy()
        self.minis: dict[str, tk.Canvas] = {}
        self._mini_args: list[tuple] = []
        board = {k.position_id: k.char for k in self.app.layout.keys}
        per_row = 2 if len(shown) == 4 else 3
        for i, (slot, r) in enumerate(shown):
            chars, altgr = self.data.sources[r["name"]] if slot else (
                board, self.data.altgr_by_id(board, self.app.geometry))
            box = tk.Frame(self.previews, bg=BG)
            row, col = divmod(i, per_row)
            box.grid(row=row, column=col, sticky="nw", padx=(px(PREVIEW_GAP) if col else 0, 0),
                     pady=(px(10) if row else 0, 0))
            head = tk.Frame(box, bg=BG)
            head.pack(anchor="w", pady=(0, px(4)))
            mark = tk.Canvas(head, width=px(30), height=px(14), bg=BG, highlightthickness=0)
            mark.pack(side="left", padx=(0, px(6)))
            polar.swatch(mark, slot, px(30), px(14))
            tk.Label(head, text=r["name"], bg=BG, fg=TEXT, font=(FONT, 9, "bold")).pack(side="left")
            mini = tk.Canvas(box, bg=BG, highlightthickness=0)
            mini.pack()
            only = {pid: ch for pid, ch in altgr.items() if ch in r["altgr"]}     # дублі базових літер не показуємо
            self._mini_args.append((mini, r["name"] if slot else None, chars, only))
            self.minis[r["name"]] = mini
        self._draw_minis()

    # --- теплові мапи мініатюр
    def _show_heat(self, kind) -> None:
        self.heat_shown = kind
        self._paint_heat_buttons()
        self._draw_minis()

    def _draw_minis(self) -> None:
        maps = [self._heat_values(name, chars, only) for _, name, chars, only in self._mini_args]
        top = max((v for values in maps if values for v in values.values()), default=0.0)
        for (mini, _, chars, only), values in zip(self._mini_args, maps):
            cells = heat.cells(values, self.heat_shown, top) if values else None
            mini_board.draw(mini, self.data.geometry, self.data.geometry_name, chars, only, px(PREVIEW_W), cells)
        self.heat_note.config(text=self._heat_note(maps))

    def _heat_values(self, name: str | None, chars: dict, altgr: dict) -> dict | None:
        """{id клавіші: число} увімкненої мапи; name None — дошка. Статистика й ваги — як у головному вікні."""
        if self.heat_shown is None:
            return None
        if self.heat_shown == "freq":
            return heat.frequency_by_key(chars, altgr, self.app.statistic)
        board = self.app.layout.keys
        keys = self.data.scored_layout(name).keys if name else board
        if sorted(k.char for k in keys) != sorted(k.char for k in board):
            return None                        # скорер рахує лише той самий набір символів
        try:
            values = heat.penalty(self.app.engine, keys)
        finally:
            self.app.engine.update_layout(board)
        # літери лише з AltGr скорер бачить на вільних клавішах — на мініатюрі їх там нема
        return {pid: v / SCORE_SCALE for pid, v in values.items() if chars.get(pid, "").strip()}

    def _heat_note(self, maps: list) -> str:
        if self.heat_shown is None:
            return ""
        names = [name or BOARD for (_, name, _, _), values in zip(self._mini_args, maps) if values is None]
        if names:
            return f"Інший набір символів, незручність не порахувати: {', '.join(names)}."
        text = {"freq": "% натискань", "pain": "штраф через літеру на клавіші"}[self.heat_shown]
        if self.heat_shown == "pain" and any(r["altgr"] for slot, r in self._shown if slot):
            text += "; літери на AltGr не враховано"
        return text

    def _note_text(self, shown) -> str:
        lines = [f"Дошку не оцінити: {self.problem}."] if self.problem else []
        for _, r in shown:
            if r["altgr_share"] >= 0.5:
                lines.append(f"{r['name']}: {' '.join(r['altgr'])} — на AltGr, {number(r['altgr_share'], '%')} натискань. "
                             "Скільки коштує тримати AltGr, графік не показує.")
        if self.app.uses_own_fingers():
            lines.append("Сили пальців з вікна «Пальці» тут не враховано.")
        if self.app.statistic_file is not None:
            lines.append("Рахується за вбудованою статистикою, а не за вибраним файлом.")
        return "\n".join(lines)

    # --- вікно
    def exists(self) -> bool:
        try:
            return bool(self.win.winfo_exists())
        except tk.TclError:
            return False

    def close(self) -> None:
        if self.exists():
            self.win.destroy()

    def hide(self) -> None:
        """Сховати вікно й показати дошку; «Порівняння» поверне його з тим самим вибором і на те саме місце."""
        self._place = "+" + self.win.geometry().split("+", 1)[1] if "+" in self.win.geometry() else None
        self.hidden = True
        self.win.withdraw()
        owner = self.app.root.winfo_toplevel()
        owner.lift()
        owner.focus_force()

    def raise_(self) -> None:
        if self.hidden:
            self.hidden = False
            self.refresh()
            if self._place:
                self.win.geometry(self._place)
        self.win.deiconify()
        self.win.lift()
        self.win.focus_force()
