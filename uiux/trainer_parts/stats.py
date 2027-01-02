"""Статистика тренажера: літери, слабкі місця, рівень, скидання, підсумок рядка."""

import time
from config import settings
from core import features, trainer
from tkinter import messagebox
from uiux.theme import FONT
from uiux.trainer_parts.consts import _saved_dict


class StatsMixin:
    """Статистика по літерах і сесіях (trainer_stats.json), рівень і «Сам підвищуй»."""

    def _stats_chars(self) -> int:
        """Ширина stats_label у «знаках» Tk (ширина «0» шрифту) — під найширший текст _show_stats."""
        font = (FONT, 10)
        widest = max(int(self.win.tk.call("font", "measure", font, t)) for t in (
            "Останній рядок: 9999 зн/хв · 999 сл/хв · 100%",
            "Швидкість: 9999 зн/хв · 999 сл/хв · Точність: 100%",
            "Сесія (9999 ряд.): 9999 зн/хв · 999 сл/хв · 100%"))
        zero = max(1, int(self.win.tk.call("font", "measure", font, "0")))
        return -(-widest // zero) + 1

    def _reset_stats(self):
        if not messagebox.askyesno("Статистика", "Забути статистику по літерах для цієї клавіатури (і отриману з телефона)?",
                                   parent=self.win):
            return
        self.stats = {}
        self._merged = True                     # і поточний рядок не рахувати
        trainer.save_stats(self.geometry_name, self.stats)
        trainer.clear_imported(self.geometry_name)   # і отримане з телефона
        self.imported = {}
        if features.enabled("fading"):
            self._reset_fading()
        self._show_weak()

    def _merge_session(self):
        """Натискання поточного рядка -> статистика (раз на рядок, і для недодрукованого)."""
        if self._merged or not hasattr(self, "session"):
            return
        self._merged = True
        if self.session.pos or self.session.errors:
            trainer.merge_stats(self.stats, self.session)
            trainer.save_stats(self.geometry_name, self.stats)
            self._fade_learn()

    def _show_weak(self):
        weak = trainer.weak_letters(trainer.combined_stats(self.stats, self.imported), set(self.order))
        if not weak:
            self.weak_label.config(text="Слабкі літери: ще замало натискань")
            return
        parts = [f"{ch} {acc:.0f}%" + (f" {ms:.0f} мс" if ms else "") for ch, acc, ms in weak]
        self.weak_label.config(text="Слабкі літери: " + " · ".join(parts))

    def _on_level(self, value):
        level = int(float(value))
        if level == self.level and hasattr(self, "session"):
            return
        self.level = level
        self.level_lines = []
        levels = {**_saved_dict("trainer_levels"), self.geometry_name: level}
        settings.save(trainer_levels=levels)
        if hasattr(self, "session"):
            self._new_line(keep_quote=True)

    def _show_stats(self):
        s = self.session
        now = time.monotonic()
        if s.pos == 0 and s.errors == 0 and self.done_lines:
            cpm, acc, wpm = self.done_lines[-1]  # новий рядок ще не почато — не нулі, а попередній
            line = f"Останній рядок: {cpm:.0f} зн/хв · {wpm:.0f} сл/хв · {acc:.0f}%"
        else:
            line = (f"Швидкість: {s.cpm(now):.0f} зн/хв · {s.wpm(now):.0f} сл/хв"
                    f" · Точність: {s.accuracy():.0f}%")
        if self.done_lines:
            n = len(self.done_lines)
            cpm, acc, wpm = (sum(r[k] for r in self.done_lines) / n for k in range(3))
            line += f"\nСесія ({n} ряд.): {cpm:.0f} зн/хв · {wpm:.0f} сл/хв · {acc:.0f}%"
        self.stats_label.config(text=line)
