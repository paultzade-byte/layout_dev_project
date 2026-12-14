"""Звідки рядок: режими (Слова, Поєднання, Чергування, Перекати, Літери, Класика, Свій текст), цитати, «10 сл.»."""

from config import settings
from core import trainer
from pathlib import Path
from tkinter import filedialog, messagebox
from uiux.theme import ACCENT, ACCENT_TEXT, BUTTON, BUTTON_HOVER, TEXT, px
from uiux.trainer_parts.consts import (
    GENERATED_MODES, NO_LEVEL_MODES, PASTED_FILE, REROLLS, STUDENT_STUB, _saved_dict, _saved_int,
)
from uiux.trainer_parts.dialogs import ask_letters, ask_own_text


class SourcesMixin:
    """Режими тренажера і наступний рядок (core/trainer.py генерує, тут — вибір і перемикачі)."""

    def _update_auto_button(self):
        self.button_auto.config(text="Сам підвищуй: так" if self.auto_level else "Сам підвищуй: ні")

    def _toggle_auto(self):
        self.auto_level = not self.auto_level
        settings.save(trainer_auto_level=self.auto_level)
        self._update_auto_button()

    def _update_checks(self):
        """Де опція не діє — сіра і знята (ні на що не впливає); збережене значення вертається
        в режимах, де діє. Інакше сіра галочка, яку не зняти, — наче «Великі» є і в «Словах»."""
        for c in (self.check_caps, self.check_punct):
            on = self.mode in c.modes
            c.config(state="normal" if on else "disabled", variable=c.var if on else c.off)

    def _update_mode_buttons(self):
        for mode, b in self.mode_buttons.items():
            on = mode == self.mode
            b.config(bg=ACCENT if on else BUTTON, fg=ACCENT_TEXT if on else TEXT,
                     activebackground=ACCENT if on else BUTTON_HOVER)
        self._update_words_button()

    def _update_words_button(self):
        """«10 сл.» — лише в «Словах» (в інших режимах сховано, щоб не плутала)."""
        self.button_words.config(text=f"{self.words} сл.")
        if self.mode == "words":
            if not self.button_words.winfo_manager():
                self.button_words.pack(side="left", padx=(0, px(8)), after=self.scale)
        elif self.button_words.winfo_manager():
            self.button_words.pack_forget()

    def _cycle_words(self):
        self.words = trainer.next_word_count(self.words)
        settings.save(trainer_words=self.words)
        self._update_words_button()
        if self.mode == "words":
            self._new_line()

    def _load_own(self, path) -> bool:
        """Уривки файлу path під поточні «Великі» / «Розділові»; місце — з settings."""
        if not path:
            return False
        try:
            text = trainer.read_text_file(path)
        except OSError:
            return False
        letters = set(self.order)
        text = "".join(ch for ch in text if not ch.isalpha() or ch.lower() in letters)   # чого нема на розкладці
        chunks = trainer.text_chunks(text, self.caps.get(), self.punct.get())
        if not chunks:
            return False
        self.own_file, self.own_chunks = str(path), chunks
        self.own_idx = _saved_int(_saved_dict("trainer_own_pos").get(self.own_file)) % len(chunks)
        return True

    def _pasted_path(self) -> Path:
        from config.paths import user_data_dir
        return user_data_dir() / PASTED_FILE

    def _own_name(self) -> str:
        """Як підписати «Свій текст»: ім'я файлу чи «вставлений текст»."""
        if self.own_file and Path(self.own_file) == self._pasted_path():
            return "вставлений текст"
        return Path(self.own_file).name if self.own_file else ""

    def _ask_own(self) -> bool:
        """«Свій текст…»: вікно з полем для вставки (і «З файлу…»). True — текст є, режим можна вмикати."""
        pasted = self._pasted_path()
        initial = ""
        if self.own_file and Path(self.own_file) == pasted:
            try:
                initial = trainer.read_text_file(pasted)
            except OSError:
                pass
        answer = ask_own_text(self.win, initial)
        if answer is None:
            return False
        kind, text = answer
        if kind == "file":
            return self._choose_own()
        return self._use_pasted(text)

    def _use_pasted(self, text: str) -> bool:
        """Вставлений текст -> файл у теці налаштувань (щоб місце й уривки жили, як у файлу);
        новий текст — з першого уривка."""
        if not trainer.text_chunks("".join(ch for ch in text if not ch.isalpha() or ch.lower() in set(self.order))):
            messagebox.showerror("Свій текст", "У тексті нема нічого, що можна набрати цією розкладкою.",
                                 parent=self.win)
            return False                        # попередній вставлений текст не затираємо
        pasted = self._pasted_path()
        try:
            old = trainer.read_text_file(pasted) if pasted.exists() else None
            pasted.write_text(text, encoding="utf-8")
        except OSError:
            messagebox.showerror("Свій текст", "Не вдалося зберегти вставлений текст.", parent=self.win)
            return False
        if old != text:
            pos = _saved_dict("trainer_own_pos")
            pos.pop(str(pasted), None)
            settings.save(trainer_own_pos=pos)
        if not self._load_own(pasted):
            messagebox.showerror("Свій текст", "У тексті нема нічого, що можна набрати цією розкладкою.",
                                 parent=self.win)
            return False
        settings.save(trainer_own_file=self.own_file)
        return True

    def _ask_letters(self) -> bool:
        """«Літери…»: вибрати літери для вправи. True — вибрано хоч одну."""
        letters = [c for c in trainer.ALPHABET if c in self.order and c != "'"]
        chosen = ask_letters(self.win, letters, self.drill)
        if not chosen:
            return False
        self.drill = chosen
        settings.save(trainer_drill_letters="".join(chosen))
        return True

    def _choose_own(self) -> bool:
        from config.paths import layouts_dir
        initial = (Path(self.own_file).parent if self.own_file and Path(self.own_file) != self._pasted_path()
                   else layouts_dir())
        path = filedialog.askopenfilename(parent=self.win, title="Свій текст для тренування",
                                          initialdir=str(initial),
                                          filetypes=[("Текст", "*.txt"), ("Усі файли", "*")])
        if not path:
            return False
        if not self._load_own(path):
            messagebox.showerror("Свій текст", "У файлі нема тексту, який можна набрати цією розкладкою.",
                                 parent=self.win)
            return False
        settings.save(trainer_own_file=self.own_file)
        return True

    def _on_student(self):
        self.toasts.show(STUDENT_STUB)

    def _set_mode(self, mode):
        if mode == "own" and (self.mode == "own" or not self.own_chunks) and not self._ask_own():
            return                              # тексту не дано — режим не міняємо
        if mode == "letters" and (self.mode == "letters" or not self.drill) and not self._ask_letters():
            return                              # літер не вибрано — теж
        keep = mode == self.mode                # повторний клік по «Класиці» цитату не міняє
        self.mode = mode
        settings.save(trainer_mode=mode)
        self._update_mode_buttons()
        self._update_checks()
        self._new_line(keep_quote=keep)

    def _select_quote(self, quote):
        """Цитата з пошуку (uiux/quote_search.py) — друкувати саме її, у «Класиці»."""
        self.mode = "quotes"
        settings.save(trainer_mode=self.mode)
        self._update_mode_buttons()
        self._update_checks()
        self.quote = quote
        self._new_line(keep_quote=True)

    def _go(self, step: int):
        """← (step −1) / ↻ (0) / → (+1). «Класика» — по історії показаних цитат (далі за
        останню — нова випадкова), «Свій текст» — по уривках, «Слова»/«Поєднання» — ←
        нема, → — новий рядок. ↻ — той самий текст з початку в будь-якому режимі."""
        if step == 0:
            self._new_line(keep_quote=True, same_text=True)
        elif self.mode == "quotes" and 0 <= self.quote_at + step < len(self.quote_hist):
            self.quote_at += step
            self.quote = self.quote_hist[self.quote_at]
            self._new_line(keep_quote=True)
        elif step < 0 and self.mode == "own" and self.own_chunks:
            if self.own_idx > 0:
                self.own_idx -= 1
                settings.save(trainer_own_pos={**_saved_dict("trainer_own_pos"), self.own_file: self.own_idx})
                self._new_line()
        elif step > 0:
            self._new_line(advance=True)

    def _can_prev(self) -> bool:
        if self.mode == "quotes":
            return self.quote_at > 0
        return self.mode == "own" and bool(self.own_chunks) and self.own_idx > 0

    def _prev_tip(self):
        if self.mode == "quotes":
            return ("Попередня цитата." if self._can_prev()
                    else "Попередня цитата — це перша, яку показано в цьому вікні.")
        if self.mode == "own":
            return "Попередній уривок тексту." if self._can_prev() else "Це перший уривок тексту."
        return "Назад — лише в «Класиці» та «Своєму тексті»; тут рядки щоразу нові."

    def _next_tip(self):
        if self.mode == "quotes":
            return ("Наступна цитата (вперед після «←»)." if self.quote_at < len(self.quote_hist) - 1
                    else "Наступна цитата — нова випадкова.")
        if self.mode == "own":
            return "Наступний уривок тексту."
        return "Новий рядок."

    def _remember_quote(self, quote):
        """Нова показана цитата -> історія (як у браузері: після «←» гілку вперед замінює)."""
        if quote is None or (0 <= self.quote_at < len(self.quote_hist) and self.quote_hist[self.quote_at] is quote):
            return
        self.quote_hist = self.quote_hist[:self.quote_at + 1] + [quote]
        if len(self.quote_hist) > 200:
            self.quote_hist = self.quote_hist[-200:]
        self.quote_at = len(self.quote_hist) - 1

    # ------------------------------------------------------------------
    def _new_line(self, advance: bool = False, keep_quote: bool = False, same_text: bool = False):
        """advance — до наступного уривка «Свого тексту» (рядок дописано чи «Інший рядок»).
        keep_quote — у «Класиці» лишити поточну цитату (змінено лише вигляд: «Великі»,
        «Розділові», рівень…): той самий текст у новому вигляді, набір — з початку.
        same_text — «Слова»/«Поєднання»/«Чергування»/«Перекати»: той самий рядок з початку (↻)."""
        old_text = self.session.text if same_text and hasattr(self, "session") else None
        self._merge_session()
        if advance and self.mode == "own" and self.own_chunks:
            self.own_idx += 1
            if self.own_idx >= len(self.own_chunks):
                self.own_idx = 0
                self.toasts.show("Текст закінчився — знову з початку")
            pos = {**_saved_dict("trainer_own_pos"), self.own_file: self.own_idx}
            settings.save(trainer_own_pos=pos)
        self.allowed = trainer.letters_at(self.order, self.level)
        self.focus = self.allowed[-1] if self.level > 0 else None
        quote = None
        if self.mode == "quotes":
            quote = (self.quote if keep_quote and self.quote
                     else trainer.pick_quote(self.quotes, self.order, self.rng, self.quote))
        own = self.mode == "own" and bool(self.own_chunks)
        drill = self.mode == "letters" and bool(self.drill)
        self.scale.config(state="disabled" if quote or own or drill else "normal")
        n, total = len(self.allowed), len(self.order)
        if self.mode == "ngrams":
            targets = trainer.hard_targets(self.hard_ngrams, self.allowed)
        elif self.mode == "rolls":
            targets = trainer.roll_targets(self.source.bigrams, self.fingers, self.allowed)
        else:
            targets = []
        alternation = self.mode == "alternation" and len({self.fingers[c][0] for c in self.allowed
                                                          if c in self.fingers}) > 1
        self.marked = {self.focus} if self.focus else set()   # рамка на схемі
        if own:
            self.allowed, self.focus, self.marked = list(self.order), None, set()
            text = self.own_chunks[self.own_idx]
            n, info = total, f" · {self._own_name()}: {self.own_idx + 1} з {len(self.own_chunks)}"
        elif drill:
            self.allowed, self.focus, self.marked = list(self.order), None, set(self.drill)
            text = old_text or self._generate(targets, alternation)
            n, info = total, " · літери: " + " ".join(self.drill)
        elif quote:
            self.quote, self.allowed, self.focus = quote, list(self.order), None
            self._remember_quote(quote)
            text = trainer.quote_text(quote, self.caps.get(), self.punct.get())
            n, info = total, " · цитата: усі літери"
        elif targets:
            text = old_text or self._generate(targets, alternation)
            info = " · " + " ".join(g for g, _ in targets[:6]) + ("…" if len(targets) > 6 else "")
        elif alternation:
            text = old_text or self._generate(targets, alternation)
            info = f" · нова: «{self.focus}»" if self.focus else " · домашній ряд"
        else:
            text = old_text or self._generate(targets, alternation)
            info = f" · нова: «{self.focus}»" if self.focus else " · домашній ряд"
            if self.mode == "ngrams":
                info += " · важких поєднань з цих літер нема"
            elif self.mode == "rolls":
                info += " · перекатів з цих літер нема"
            elif self.mode == "alternation":
                info += " · відкриті літери лише на одній руці"
            elif self.mode == "quotes":
                info += " · цитат, що набираються цією розкладкою, нема"
        if not (own or quote or old_text) and self.mode in GENERATED_MODES:
            # рідкісний задовгий рядок (на рядок вище за пробні) — інший, щоб рамка не росла
            limit = self._reserved_lines()
            for _ in range(REROLLS):
                if self._count_lines(text) <= limit:
                    break
                text = self._generate(targets, alternation)
        self.session = trainer.Session(text)
        self._merged = False
        self.letters_label.config(text=f"{n} з {total}{info}")
        self._paint_board()
        self._fit_text()
        self._render()
        self._show_stats()
        self._show_weak()
        self.button_prev.config(state="normal" if self._can_prev() else "disabled")

    def _generate(self, targets, alternation: bool) -> str:
        """Новий рядок «Слів» / «Поєднань» / «Чергування» / «Перекатів» / «Літер» (і запасний — «Класики»)."""
        if self.mode == "letters" and self.drill:
            return self.source.letter_drill_line(self.drill, self.order)
        if targets:
            return self.source.ngram_line(targets, self.allowed)
        if alternation:
            return self.source.alternation_line(self.allowed, self.fingers, self.focus)
        weak = [ch for ch, _, _ in trainer.weak_letters(trainer.combined_stats(self.stats, self.imported),
                                                        set(self.allowed), trainer.WEAK_TOP)]
        words = self.mode == "words"
        return self.source.line(self.allowed, self.focus, weak=weak,
                                words=self.words if words else None, punct=words and self.punct.get(),
                                caps=words and self.caps.get())
