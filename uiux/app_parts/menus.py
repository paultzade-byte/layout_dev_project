"""Меню CPU і «Статистика» (корпус): частка процесора й файл статистики для пошуку."""

import tkinter as tk
from config import settings, stats_files
from config.main_config import STATISTIC
from config.paths import layouts_dir
from core import throttle
from pathlib import Path
from tkinter import filedialog, messagebox
from uiux.theme import ACCENT, ACCENT_TEXT, BUTTON, FONT, TEXT


class MenusMixin:
    """Меню «CPU ▾» і «Статистика ▾»."""

    def _update_cpu_button(self):
        self.button_cpu.config(text=f"CPU: {self.processor.cpu_percent}% ▾")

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

    def show_stats_menu(self):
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
        b = self.button_stats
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
