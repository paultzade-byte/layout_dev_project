"""Затінення схеми в тренажері (прапорець fading): кнопка, рівень, видимість кожної клавіші.

Правила — core/trainer/fading.py; малює view.py (_paint_board), питаючи fade_visibility / next_visibility.
"""

import tkinter as tk

from config import settings
from core import features, trainer
from uiux import tooltip
from uiux.theme import BG, FONT, TEXT, px
from uiux.trainer_parts.consts import _button

FADE_TITLES = {"off": "ні", "all": "вся клавіатура", "letters": "по літерах"}


class FadingMixin:
    """Схема-підказка зникає: уся за рівнем або літери по черзі, від найчастішої."""

    def _init_fading(self, saved: dict, unigrams: dict):
        mode = saved.get("trainer_fade") if features.enabled("fading") else "off"
        self.fade_mode = mode if mode in trainer.FADE_MODES else "off"
        self.fade_level, self.fade_letters = trainer.load_fading(self.geometry_name)
        self.fade_wpm = trainer.start_fade_wpm(saved.get("trainer_fade_wpm"))    # поріг, сл/хв
        self.fade_lines = []        # (зн/хв, точність, сл/хв) рядків на поточному рівні затінення
        # літера -> клавіша, де її набирають (AltGr-символ — на клавіші своєї літери)
        self.fade_places = {ch: pid for pid, ch in self.chars.items()
                            if ch and (ch in trainer.ALPHABET or ch in trainer.WORD_PUNCT)}
        for base, ch in self.altgr.items():
            if ch in trainer.ALPHABET and base in self.fade_places:
                self.fade_places.setdefault(ch, self.fade_places[base])
        self.fade_order = sorted(self.fade_places, key=lambda ch: -unigrams.get(ch, 0))   # від найчастішої
        self.fade_open = self._is_fade_open()

    def _is_fade_open(self) -> bool:
        """Поріг уже взято; увімкнене затінення вищий поріг не вимикає."""
        return self.fade_mode != "off" or trainer.fade_open(self.history, self.fade_wpm)

    def _build_fading(self, parent):
        self.button_fade = _button(parent, "", self._cycle_fade)
        self.button_fade.pack(side="left")
        tooltip.add(self.button_fade, "Схема поступово зникає. Після помилки потрібна клавіша проявляється, "
                    "доки її не натиснуто.\n"
                    "Вся клавіатура: блідне на сходинку за тим самим правилом, що й «Сам підвищуй» "
                    "(вимкнено — лише кнопками − +).\n"
                    "По літерах: від найчастішої до найрідкіснішої; літера, у якій почалися помилки, проявляється.")
        self.button_fade_wpm = _button(parent, "", self._cycle_fade_wpm)
        self.button_fade_wpm.pack(side="left", padx=(px(6), 0))
        tooltip.add(self.button_fade_wpm, "Від якої швидкості рядка затінення доступне і темнішає: клік — інша "
                    f"({' → '.join(str(n) for n in trainer.FADE_SPEEDS)} → знову {trainer.FADE_SPEEDS[0]}). "
                    "Запам'ятовується.")
        self.fade_box = tk.Frame(parent, bg=BG)
        self.button_fade_less = _button(self.fade_box, "−", lambda: self._set_fade_level(self.fade_level - 1))
        self.button_fade_less.pack(side="left", padx=(px(6), 0))
        self.fade_label = tk.Label(self.fade_box, bg=BG, fg=TEXT, font=(FONT, 10))
        self.fade_label.pack(side="left", padx=px(4))
        self.button_fade_more = _button(self.fade_box, "+", lambda: self._set_fade_level(self.fade_level + 1))
        self.button_fade_more.pack(side="left")
        self._update_fade_button()

    def _update_fade_button(self):
        self.button_fade.config(text=f"Затінення: {FADE_TITLES[self.fade_mode]}",
                                state="normal" if self.fade_open else "disabled")
        self.button_fade_wpm.config(text=f"від {self.fade_wpm:g} сл/хв")
        self.fade_label.config(text=f"{self.fade_level} з {trainer.FADE_STEPS}")
        self.button_fade_less.config(state="normal" if self.fade_level > 0 else "disabled")
        self.button_fade_more.config(state="normal" if self.fade_level < trainer.FADE_STEPS else "disabled")
        if self.fade_mode == "all":
            self.fade_box.pack(side="left", after=self.button_fade_wpm)
        else:
            self.fade_box.pack_forget()

    def _cycle_fade(self):
        self.fade_mode = trainer.next_fade_mode(self.fade_mode)
        self.fade_lines = []
        settings.save(trainer_fade=self.fade_mode)
        self._update_fade_button()
        self._paint_board()

    def _cycle_fade_wpm(self):
        self.fade_wpm = trainer.next_fade_wpm(self.fade_wpm)
        settings.save(trainer_fade_wpm=self.fade_wpm)
        self.fade_open = self._is_fade_open()
        self._update_fade_button()

    def _set_fade_level(self, level: int):
        self.fade_level = max(0, min(level, trainer.FADE_STEPS))
        self.fade_lines = []
        trainer.save_fading(self.geometry_name, self.fade_level, self.fade_letters)
        self._update_fade_button()
        self._paint_board()

    def _fade_line_done(self, line: tuple[float, float, float]):
        """Рядок дописано: відкрити затінення на потрібній швидкості або зробити наступну сходинку."""
        if not features.enabled("fading"):
            return
        if not self.fade_open and self._is_fade_open():
            self.fade_open = True
            self._update_fade_button()
            self.toasts.show(f"{self.fade_wpm:g} сл/хв є — доступне «Затінення»")
        if self.fade_mode == "letters":
            self._merge_session()                # спершу натискання цього рядка -> записи літер
            order = [ch for ch in self.fade_order if ch in self.allowed]
            trainer.advance(self.fade_letters, set(self.session.text.lower()), order, self.fade_places, line[2],
                            self.fade_wpm)
            trainer.save_fading(self.geometry_name, self.fade_level, self.fade_letters)
        if self.fade_mode != "all" or not self.auto_level:
            return
        self.fade_lines.append(line)
        if self.fade_level < trainer.FADE_STEPS and trainer.board_step_up(self.fade_lines, self.fade_wpm):
            self._set_fade_level(self.fade_level + 1)

    def _fade_learn(self):
        """Натискання рядка -> записи літер (разом зі статистикою, _merge_session)."""
        if self.fade_mode == "letters":
            trainer.learn(self.fade_letters, self.session, self.fade_places)
            trainer.save_fading(self.geometry_name, self.fade_level, self.fade_letters)

    def _reset_fading(self):
        self.fade_letters = {}
        self._set_fade_level(0)

    # ------------------------------------------------------------------
    def _is_new_letter(self, ch: str) -> bool:
        """Щойно відкрита літера, яку ще майже не набирали: її місце людина знати не може."""
        rec = self.stats.get(ch, {})
        return ch == self.focus and rec.get("hits", 0) + rec.get("misses", 0) < trainer.MIN_SAMPLES

    def fade_visibility(self, ch: str) -> float:
        """Видимість літери на схемі: 1 — як завжди, 0 — порожня клавіша."""
        if self.fade_mode == "all":
            return 1.0 if self._is_new_letter(ch) else trainer.VISIBILITY[self.fade_level]
        if self.fade_mode == "letters":
            return trainer.VISIBILITY[trainer.letter_step(self.fade_letters.get(ch), self.fade_places.get(ch))]
        return 1.0

    def next_visibility(self, nxt: str) -> float:
        """Видимість підсвітки наступної клавіші; після помилки — повна."""
        s = self.session
        if self.fade_mode == "off" or s.pos in s.wrong_at:
            return 1.0
        return self.fade_visibility(nxt.lower())
