"""Кнопки вікна: make_button (кольори груп під скін) і ButtonPanel — нижній ряд кнопок."""

import sys
import tkinter as tk
from core import export
from uiux.app_parts.consts import NEW_LOOK
from uiux.theme import (
    ACCENT, ACCENT_TEXT, BG, BUTTON, BUTTON_HOVER, BUTTON_STYLE, BUTTON_TEXT, FONT, GROUP_COLORS, RADIUS, TEXT, TEXT_DIM, blend,
    px,
)
from uiux.widgets import RoundButton



def make_menu(parent) -> tk.Menu:
    """Випадне меню в кольорах скіну (усі «… ▾» кнопки апки)."""
    return tk.Menu(parent, tearoff=0, bg=BUTTON, fg=TEXT, activebackground=ACCENT, activeforeground=ACCENT_TEXT,
                   disabledforeground=TEXT_DIM, font=(FONT, 10), bd=0)


def popup_below(menu: tk.Menu, button) -> tk.Menu:
    """Показує меню під кнопкою; повертає його (тести закривають через unpost)."""
    menu.tk_popup(button.winfo_rootx(), button.winfo_rooty() + button.winfo_height())
    return menu

# Нижній ряд кнопок на Linux: шрифт Ubuntu ширший за Segoe UI, і ряд Corne (9 кнопок)
# виходив 995 px при дошці 860 — вікно ширшало, праворуч порожньо. Тут дрібніший шрифт
# і вужчі поля (ряд ~854 px); Windows / macOS — як було (11 pt, поля 16).
ROW_FONT_SIZE, ROW_PADX = (10, 12) if sys.platform.startswith("linux") else (11, 16)


def make_button(parent, text, command, small=False, color=None, row=False):
    """Кнопка апки: заокруглена (uiux.widgets.RoundButton), hover — сама.
    color — кнопка групи: рамка і текст цього кольору, hover — його відтінок.
    row — кнопка нижнього ряду (ButtonPanel): розмір під ОС, див. ROW_FONT_SIZE."""
    size, padx = (9, 8) if small else (ROW_FONT_SIZE, ROW_PADX) if row else (11, 16)
    if BUTTON_STYLE == "outline":   # nostalgia: рамка й текст кольору групи
        bg, fg, hover = BUTTON, color or TEXT, blend(color, BUTTON, 0.25) if color else BUTTON_HOVER
    elif BUTTON_STYLE == "tint" and color:   # заливка кольором групи, текст — TEXT
        bg, fg, hover = color, TEXT, blend(TEXT, color, 0.12)
    else:   # колір групи — мітка (смужка / лінія / тінь / борт), текст — BUTTON_TEXT
        bg, fg, hover = BUTTON, BUTTON_TEXT, BUTTON_HOVER
    return RoundButton(
        parent, text=text, command=command, font=(FONT, size, "bold"),
        bg=bg, fg=fg, outline=color, activebackground=hover, disabledforeground=TEXT_DIM,
        padx=padx, pady=3 if small else 6, radius=(6 if small else 8) if BUTTON_STYLE == "outline" else RADIUS,
    )


INNER_GAP = 6     # px між кнопками однієї групи


GROUP_GAP = 18    # px між групами щонайменше


class ButtonPanel:
     def __init__(
         self,
         root,
         logic
     ):
         self.root = root
         self.logic = logic
         # групи по 1–2 кнопки одного кольору (GROUP_COLORS): усередині групи INNER_GAP, між
         # групами — «пружини» (не менше GROUP_GAP, вільне місце порівну), тож ряд у будь-якому
         # режимі тягнеться від краю до краю дошки; сховану групу прибирає arrange()
         self.button_frame = tk.Frame(self.root, bg=BG)
         self.button_frame.pack(fill="x", padx=px(20), pady=(0, px(14)))
         group = lambda: tk.Frame(self.button_frame, bg=BG)
         if NEW_LOOK:
             # файлові кнопки — у невидимій рамці: їх логіку (стан, підказки, тести) викликає меню
             # «Файли» (LayoutBuilderApp.show_file_menu), у ряду їх нема
             kb, run, train = (group() for _ in range(3))
             open_ = save = picture = self.file_frame = group()
             self.groups = [run, train, kb]
         else:
             kb, run, train, open_, save, picture = (group() for _ in range(6))
             self.groups = [kb, run, train, open_, save, picture]

         # клавіатура: шари <-> розкладка на екрані (scripts/zmk/keyboard_sync.py)
         self.keyboard_frame = kb
         self.button_kb_write = make_button(kb, "На клаву", self.logic.on_keyboard_write, color=GROUP_COLORS["keyboard"], row=True)
         self.button_kb_read = make_button(kb, "З клави", self.logic.on_keyboard_read, color=GROUP_COLORS["keyboard"], row=True)
         self.button_start = make_button(run, "Start", self.logic.toggle_optimization, color=GROUP_COLORS["run"], row=True)
         self.button_reheat = make_button(
             run, "Reheat",
             lambda: self.logic.processor.optimizer.reheat() if self.logic.processor.optimizer else None,
             color=GROUP_COLORS["run"], row=True)
         # тренажер друку на розкладці з дошки (uiux/trainer.py), модальне вікно
         self.button_train = make_button(train, "Тренування", self.logic.on_train, color=GROUP_COLORS["train"], row=True)
         # файли: розкладка (json) і картинка — завжди через діалог, юзер бачить куди
         self.button_open = make_button(open_, "Відкрити…", self.logic.on_open, color=GROUP_COLORS["open"], row=True)
         self.button_save = make_button(save, "Зберегти", self.logic.on_save, color=GROUP_COLORS["save"], row=True)
         self.button_save_as = make_button(save, "Зберегти як…", self.logic.on_save_as, color=GROUP_COLORS["save"], row=True)
         self.button_screenshot = make_button(picture, "Скрін", self.logic.on_screenshot, color=GROUP_COLORS["picture"], row=True)
         # експорт в ОС (.klc / xkb / .keylayout) — лише «Звичайна» (core/export.py)
         self.button_export = make_button(picture, "Експорт…", self.logic.on_export, color=GROUP_COLORS["picture"], row=True)
         if NEW_LOOK:   # тренування — по центру і трохи помітніше
             self.button_train.config(font=(FONT, ROW_FONT_SIZE + 1, "bold"), padx=ROW_PADX + 10)
         for g in self.groups:
             buttons = g.winfo_children()
             for b in buttons:
                 b.pack(side="left", padx=(0, px(INNER_GAP)) if b is not buttons[-1] else 0)
         if NEW_LOOK:   # Reheat — лише під час пошуку (FEATURES.md §4), show_reheat
             self.button_reheat.pack_forget()
             self.button_start.pack_configure(padx=0)
         self.arrange(keyboard=True, export=True)

     def show_reheat(self, on: bool) -> None:
         """Нові скіни: Reheat видно лише під час пошуку; «Ностальгія» — завжди (як було)."""
         if not NEW_LOOK or on == bool(self.button_reheat.winfo_manager()):
             return
         if on:
             self.button_start.pack_configure(padx=(0, px(INNER_GAP)))
             self.button_reheat.pack(side="left", after=self.button_start)
         else:
             self.button_reheat.pack_forget()
             self.button_start.pack_configure(padx=0)

     def arrange(self, keyboard: bool, export: bool) -> None:
         """Групи в ряд з пружинами між ними; keyboard / export — чи видно «На клаву / З клави»
         і «Експорт…». Викликається на старті й при кожному перемиканні режиму."""
         if NEW_LOOK:
             return self._arrange_new(keyboard)
         if export and not self.button_export.winfo_manager():
             self.button_screenshot.pack_configure(padx=(0, px(INNER_GAP)))
             self.button_export.pack(side="left")
         elif not export and self.button_export.winfo_manager():
             self.button_export.pack_forget()
             self.button_screenshot.pack_configure(padx=0)
         frame = self.button_frame
         for g in self.groups:
             g.grid_forget()
         for col in range(2 * len(self.groups)):
             frame.columnconfigure(col, weight=0, minsize=0)
         shown = [g for g in self.groups if keyboard or g is not self.keyboard_frame]
         for i, g in enumerate(shown):
             g.grid(row=0, column=2 * i)
             if i:
                 frame.columnconfigure(2 * i - 1, weight=1, minsize=px(GROUP_GAP))

     def _arrange_new(self, keyboard: bool) -> None:
         """Нові скіни: ліворуч Start / Reheat, по центру Тренування (справді по центру: бокові
         колонки однакової ширини), праворуч На клаву / З клави (лише Corne). Експорт — у меню «Файли»."""
         frame = self.button_frame
         run, train, kb = self.groups
         frame.columnconfigure(0, weight=1, uniform="side")
         frame.columnconfigure(1, weight=0)
         frame.columnconfigure(2, weight=1, uniform="side")
         run.grid(row=0, column=0, sticky="w")
         train.grid(row=0, column=1, padx=px(GROUP_GAP))
         if keyboard:
             kb.grid(row=0, column=2, sticky="e")
         else:
             kb.grid_forget()

         # drop-down with a list of keyboard matrices
         # combo = ttk.Combobox(self.button_frame, values=options, state="readonly")
         # combo.set("Select your layout")
         # combo.pack(pady=20)
