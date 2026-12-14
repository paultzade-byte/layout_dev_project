"""Натискання в тренажері: перекладач (друк на чужій розкладці ОС), перевірка символу, Esc."""

import time
import tkinter as tk
from config import settings
from core import trainer
from uiux import tooltip
from uiux.theme import BG, FONT, PANEL, TEXT, TEXT_DIM, px
from uiux.trainer_parts.consts import CAPS_MODES, NO_LEVEL_MODES, TEXT_MODES, _saved_dict


class InputMixin:
    """Клавіші: переклад фізичної клавіші в літеру дошки, перевірка, Esc — рядок спочатку."""

    # ------------------------------------------------------------------
    def _translate_tip(self):
        if not self.can_translate:
            return ("Corne сама надсилає літери з прошивки — друкуй як є. Перекладач фізичних клавіш "
                    "є для звичайної клавіатури.")
        return ("Перекладати: у системі стоїть звичайна розкладка (ЙЦУКЕН чи англійська), а тренажер "
                "бере літеру з цієї розкладки за фізичною клавішею — можна вчитись, не встановлюючи її. "
                "AltGr (правий Alt) — другий символ клавіші.\n"
                "Як є: розкладку вже встановлено в систему — літери беруться такі, як надсилає система.")

    def _update_translate_button(self):
        text = "Клавіші: перекладати" if self.translate else "Клавіші: як є"
        self.button_translate.config(text=text, state="normal" if self.can_translate else "disabled")

    def _toggle_translate(self):
        self.translate = not self.translate
        settings.save(trainer_translate=self.translate)
        self._update_translate_button()

    def _check(self, parent, text, var, key, tip, modes=TEXT_MODES, where="«Класики» і «Свого тексту»"):
        def changed():
            settings.save(**{key: var.get()})
            if self.own_chunks:                         # і з «Класики»: інакше «Свій текст» лишиться старим
                old, idx = self.own_chunks, self.own_idx
                if self._load_own(self.own_file):       # уривки інші — лишаємось на тому ж місці тексту
                    self.own_idx = trainer.same_place(old, idx, self.own_chunks)
                    pos = {**_saved_dict("trainer_own_pos"), self.own_file: self.own_idx}
                    settings.save(trainer_own_pos=pos)
            if self.mode in TEXT_MODES:
                self._new_line(keep_quote=True)      # та сама цитата, лише в новому вигляді
            elif self.mode in modes:
                self._new_line()                     # «Слова» з / без розділових — новий рядок
        c = tk.Checkbutton(parent, text=text, variable=var, command=changed, bg=BG, fg=TEXT,
                           selectcolor=PANEL, activebackground=BG, activeforeground=TEXT,
                           disabledforeground=TEXT_DIM, highlightthickness=0, bd=0, font=(FONT, 10),
                           takefocus=0)
        c.pack(side="left", padx=(0, px(12)))
        c.modes, c.var, c.off = modes, var, tk.BooleanVar(value=False)
        tooltip.add(c, lambda: tip if self.mode in modes else tip + f"\n(Лише для {where}.)")
        return c

    # ------------------------------------------------------------------
    def _on_escape(self, _event=None):
        """Esc — той самий рядок / цитата / уривок з початку (↻); фокус — назад на друк."""
        self._go(0)
        self.win.focus_set()
        return "break"

    def _on_key(self, event):
        if event.keysym in ("Escape", "Tab", "ISO_Left_Tab"):
            return None                  # Tab / Shift+Tab — штатний перехід між кнопками
        if self.translate:
            ch = trainer.fit(self.translator.translate(event.keycode, event.char, event.state),
                             self.caps.get() and self.mode in CAPS_MODES)
        else:
            ch = trainer.fit(trainer.as_is(event.char), self.caps.get() and self.mode in CAPS_MODES)
        if ch is None:
            return "break"
        if self.win.focus_get() is not self.win:
            self.win.focus_set()         # почав друкувати — рамка фокусу з кнопки зникає
        s = self.session
        just_done, self._just_done = self._just_done, False
        if just_done and ch == " " and s.pos == 0 and s.errors == 0 and not s.text.startswith(" "):
            return "break"               # пробіл «за інерцією» після останнього слова рядка
        s.type(ch, time.monotonic())
        if s.done:
            self._just_done = True
            line = (s.cpm(time.monotonic()), s.accuracy())
            self.done_lines.append(line)
            self.last_curve = trainer.speed_curve(s.text, s.stamps)
            self.history = trainer.append_history(
                self.geometry_name, trainer.history_record(line[0], line[1], self.mode, len(s.text),
                                                           curve=self.last_curve))
            if self.charts_window is not None:
                self.charts_window.refresh()
            if self.mode not in NO_LEVEL_MODES:      # цитата / свій текст / літери — рівень не міряє
                self.level_lines.append(line)
            if self.mode not in NO_LEVEL_MODES and self.auto_level and self.level < self.levels - 1 and trainer.should_level_up(self.level_lines):
                level = self.level + 1
                self.scale.set(level)                # може сам викликати _on_level
                self.win.update_idletasks()
                self._on_level(level)                # повторний виклик з тим самим рівнем — no-op
                self.toasts.show(f"Рівень вище: нова літера «{self.allowed[-1]}»"
                                 if self.focus else "Рівень вище")
                return "break"
            self._go(+1)
            return "break"
        self._paint_board()
        self._render()
        self._show_stats()
        return "break"
