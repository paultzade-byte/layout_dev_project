"""Меню CPU і «Статистика» (корпус): частка процесора й файл статистики для пошуку.

Нові скіни (FEATURES.md §4): обидва — у вікні «Налаштування» (розділи «Обчислення» і «Статистика текстів»,
_settings_sections), а не в рядку «Детальніше». «Ностальгія» — як було, кнопки біля «Детальніше»."""

import tkinter as tk
from config import settings, stats_files
from config.main_config import STATISTIC
from config.paths import layouts_dir
from core import throttle
from pathlib import Path
from tkinter import filedialog, messagebox
from uiux.theme import ACCENT, ACCENT_TEXT, BG, BUTTON, FONT, TEXT, TEXT_DIM, px


def _alive(widget) -> bool:
    try:
        return widget is not None and bool(widget.winfo_exists())
    except tk.TclError:
        return False


class MenusMixin:
    """Меню «CPU ▾» і «Статистика ▾»."""

    def _update_cpu_button(self):
        self.button_cpu.config(text=f"CPU: {self.processor.cpu_percent}% ▾")
        for percent, b in getattr(self, "settings_cpu_buttons", {}).items():
            if _alive(b):   # пігулки у «Налаштуваннях»: вибрана — кольору акценту
                on = percent == self.processor.cpu_percent
                b.config(bg=ACCENT if on else BUTTON, fg=ACCENT_TEXT if on else TEXT)

    # ------------------------------------------- розділи вікна «Налаштування» (нові скіни)
    def _settings_sections(self, body):
        """«Обчислення» (частка процесора) і «Статистика текстів» — у вікні «Налаштування» (макети C1–C5)."""
        from uiux.app_parts.buttons import make_button
        from uiux.settings_window import section
        section(body, "Обчислення")
        row = tk.Frame(body, bg=BG)
        row.pack(fill="x")
        tk.Label(row, text="Частка процесора для пошуку", bg=BG, fg=TEXT, font=(FONT, 10)).pack(side="left")
        self.settings_cpu_buttons = {}
        for percent in throttle.CHOICES:
            b = make_button(row, f"{percent}%", lambda p=percent: self.set_cpu(p), small=True)
            b.pack(side="left", padx=(px(8) if not self.settings_cpu_buttons else px(4), 0))
            self.settings_cpu_buttons[percent] = b
        self._update_cpu_button()
        section(body, "Статистика текстів")
        row = tk.Frame(body, bg=BG)
        row.pack(fill="x")
        self.settings_stats_button = make_button(row, self._stats_menu_title(),
                                                 lambda: self.show_stats_menu(self.settings_stats_button), small=True)
        self.settings_stats_button.pack(side="left")
        tk.Label(row, text="або файл зі «Статистики текстів»", bg=BG, fg=TEXT_DIM, font=(FONT, 9)).pack(
            side="left", padx=(px(8), 0))

    def _stats_menu_title(self) -> str:
        if self.statistic_file is stats_files.BUILTIN:
            return "Вбудована — UberText, українська ▾"
        return f"{self._stats_title()} ▾"

    def show_cpu_menu(self):
        menu = tk.Menu(self.root, tearoff=0, bg=BUTTON, fg=TEXT, activebackground=ACCENT,
                       activeforeground=ACCENT_TEXT, font=(FONT, 10), bd=0)
        for percent in throttle.CHOICES:
            mark = "✓ " if percent == self.processor.cpu_percent else "    "
            note = "  (одне ядро повністю)" if percent == 100 else ""
            menu.add_command(label=f"{mark}{percent}%{note}", command=lambda p=percent: self.set_cpu(p))
        b = self.button_cpu
        menu.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())

    def set_cpu(self, percent: int):
        """Діє одразу — і на пошук, що вже йде; запам'ятовується між запусками."""
        self.processor.set_cpu_percent(percent)
        settings.save(cpu_percent=percent)
        self._update_cpu_button()

    # ---------------------------------------------------- статистика
    def _stats_title(self, full: bool = False) -> str:
        if self.statistic_file is stats_files.BUILTIN:
            return "вбудована (UberText)" if full else "вбудована"
        stem = self.statistic_file.stem
        return str(self.statistic_file) if full else (stem if len(stem) <= 28 else stem[:27] + "…")

    def _update_stats_button(self):
        self.button_stats.config(text=f"Статистика: {self._stats_title()} ▾")
        if _alive(getattr(self, "settings_stats_button", None)):
            self.settings_stats_button.config(text=self._stats_menu_title())

    def show_stats_menu(self, anchor=None):
        menu = tk.Menu(self.root, tearoff=0, bg=BUTTON, fg=TEXT, activebackground=ACCENT,
                       activeforeground=ACCENT_TEXT, font=(FONT, 10), bd=0)
        mark = lambda on: "✓ " if on else "    "
        menu.add_command(label=f"{mark(self.statistic_file is stats_files.BUILTIN)}Вбудована — UberText, українська",
                         command=lambda: self.set_statistic(stats_files.BUILTIN))
        files = stats_files.list_files()
        if files:
            menu.add_separator()
        for path, meta in files:
            ok = meta.get("language") in stats_files.OPTIMIZER_LANGS
            label = stats_files.label(path, meta) + ("" if ok else "  (поки лише українська)")
            menu.add_command(label=f"{mark(path == self.statistic_file)}{label}",
                             state="normal" if ok else "disabled",
                             command=lambda p=path: self.set_statistic(p))
        menu.add_separator()
        menu.add_command(label="    Вибрати файл…", command=self.on_stats_pick)
        b = anchor if anchor is not None else self.button_stats
        menu.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())

    def on_stats_pick(self):
        folder = stats_files.stats_dir()
        path = filedialog.askopenfilename(
            parent=self.root, title="Файл статистики",
            initialdir=str(folder if folder.is_dir() else layouts_dir()),
            filetypes=[("Статистика (JSON)", "*.json"), ("Усі файли", "*")])
        if path:
            self.set_statistic(Path(path))

    def set_statistic(self, path) -> bool:
        """Інша статистика -> новий engine у фоні (як зміна ваг); вибір запам'ятовується."""
        if self.processor.is_running:
            self.status_var.set("Спершу зупини оптимізацію (Stop), потім міняй статистику.")
            return False
        if path == self.statistic_file:
            return False
        try:
            if path is stats_files.BUILTIN:
                statistic = STATISTIC
            else:
                lang = stats_files.language(path)
                if lang is not None and lang not in stats_files.OPTIMIZER_LANGS:
                    raise ValueError(f"мова файлу — {stats_files.LANG_NAMES.get(lang, lang)}; "
                                     "оптимізатор поки працює лише з українською")
                statistic = stats_files.load(path)
        except (OSError, ValueError, TypeError, AttributeError) as error:
            messagebox.showerror("Статистика", f"Не вдалося відкрити статистику:\n{error}")
            return False
        self.statistic, self.statistic_file = statistic, path
        settings.save(statistic_file=None if path is stats_files.BUILTIN else str(path))
        self._update_stats_button()
        self._rebuild_weights(f"статистика «{self._stats_title()}»", head="Статистику змінено")
        return True
